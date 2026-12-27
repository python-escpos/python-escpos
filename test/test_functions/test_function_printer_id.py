#!/usr/bin/python
#  -*- coding: utf-8 -*-
"""tests for the printer ID query (GS I)

:author: python-escpos developers
:organization: `python-escpos <https://github.com/python-escpos>`_
:copyright: Copyright (c) 2026 `python-escpos <https://github.com/python-escpos>`_
:license: MIT
"""

import array
import logging
from typing import get_args

import pytest

from escpos.constants import PRINTER_ID, PRINTER_ID_INFO, PRINTER_ID_SINGLE_BYTE_INFO
from escpos.escpos import PrinterIdInfo
from escpos.exceptions import ValidationError
from escpos.printer import Dummy


@pytest.fixture
def driver() -> Dummy:
    """Dummy printer that allows printer_id(), so the tests can mock _read()."""
    d = Dummy()
    d._printer_id_supported = True
    return d


@pytest.mark.parametrize("info, resp", [("model_id", b"\x20"), ("type_id", b"\x02"), ("version_id", b"\x08")])
def test_printer_id_single_byte(driver, mocker, info, resp) -> None:
    """
    GIVEN a dummy printer object
    WHEN a one-byte ID is queried
    THEN send GS I n and return the byte
    """
    mocker.patch("escpos.printer.Dummy._read", return_value=resp)
    assert driver.printer_id(info) == resp
    assert driver.output == PRINTER_ID + bytes((PRINTER_ID_INFO[info],))


def test_printer_id_default_is_model_id(driver, mocker) -> None:
    """
    GIVEN a dummy printer object
    WHEN printer_id is called without arguments
    THEN the model ID is queried
    """
    mocker.patch("escpos.printer.Dummy._read", return_value=b"\x20")
    assert driver.printer_id() == b"\x20"
    assert driver.output == b"\x1dI\x01"


@pytest.mark.parametrize(
    "info, n", [("firmware", 65), ("manufacturer", 66), ("model_name", 67), ("serial", 68), ("fonts", 69)]
)
def test_printer_id_block(driver, mocker, info, n) -> None:
    """
    GIVEN a dummy printer object
    WHEN a block ID is queried
    THEN send GS I n and return the data without header and footer
    """
    mocker.patch("escpos.printer.Dummy._read", return_value=b"_TM-T88V\x00")
    assert driver.printer_id(info) == b"TM-T88V"
    assert driver.output == b"\x1dI" + bytes((n,))


def test_printer_id_block_over_several_reads(driver, mocker) -> None:
    """
    GIVEN a dummy printer object
    WHEN a block response arrives over several reads
    THEN join the reads up to the NUL footer
    """
    mocker.patch(
        "escpos.printer.Dummy._read",
        side_effect=[b"_EPSON TM-T88V Re", b"ceipt Printer\x00", b"never read"],
    )
    assert driver.printer_id("model_name") == b"EPSON TM-T88V Receipt Printer"


def test_printer_id_block_without_footer_stops(driver, mocker) -> None:
    """
    GIVEN a dummy printer object
    WHEN a block response never sends its NUL footer
    THEN stop after a bounded number of reads and return b""
    """
    read = mocker.patch("escpos.printer.Dummy._read", return_value=b"_TM-T88V")
    assert driver.printer_id("model_name") == b""
    assert read.call_count <= 82


def test_printer_id_block_one_byte_per_read(driver, mocker) -> None:
    """
    GIVEN a dummy printer object
    WHEN a full 80-byte block arrives one byte per read
    THEN read it all up to the NUL footer
    """
    data = b"x" * 80
    mocker.patch("escpos.printer.Dummy._read", side_effect=[bytes((b,)) for b in b"_" + data + b"\x00"])
    assert driver.printer_id("model_name") == data


def test_printer_id_unknown_info(driver) -> None:
    """
    GIVEN a dummy printer object
    WHEN an unknown ID is queried
    THEN raise ValueError and send nothing
    """
    with pytest.raises(ValueError, match="Unknown printer ID info"):
        driver.printer_id("color")  # type: ignore[arg-type]
    assert driver.output == b""


@pytest.mark.parametrize(
    "info, read",
    [
        ("model_id", [b""]),
        ("model_id", [b"\x20\x21"]),
        ("model_name", [b""]),
        ("model_name", [b"TM-T88V\x00"]),  # no header
        ("model_name", [b"_TM-T88V", b""]),  # no footer
    ],
)
def test_printer_id_invalid_response(driver, mocker, caplog, info, read) -> None:
    """
    GIVEN a dummy printer object
    WHEN the response is not valid
    THEN log an error and return b"", or raise ValidationError if asked
    """
    mocker.patch("escpos.printer.Dummy._read", side_effect=list(read))
    with caplog.at_level(logging.ERROR):
        assert driver.printer_id(info) == b""
    assert "Invalid printer ID data" in caplog.text

    mocker.patch("escpos.printer.Dummy._read", side_effect=list(read))
    with pytest.raises(ValidationError):
        driver.printer_id(info, raise_not_valid=True)


def test_printer_id_names_in_sync() -> None:
    """
    GIVEN the PrinterIdInfo type and the GS I constants
    WHEN they are compared
    THEN they list the same names
    """
    assert set(get_args(PrinterIdInfo)) == set(PRINTER_ID_INFO)
    assert PRINTER_ID_SINGLE_BYTE_INFO <= set(PRINTER_ID_INFO)


def test_printer_id_empty_block(driver, mocker, caplog) -> None:
    """
    GIVEN a dummy printer object
    WHEN the printer answers with an empty block
    THEN return b"" without an error, also with raise_not_valid
    """
    mocker.patch("escpos.printer.Dummy._read", return_value=b"_\x00")
    with caplog.at_level(logging.ERROR):
        assert driver.printer_id("serial", raise_not_valid=True) == b""
    assert "Invalid printer ID data" not in caplog.text


def test_printer_id_block_over_max_size(driver, mocker) -> None:
    """
    GIVEN a dummy printer object
    WHEN a block is longer than 80 data bytes
    THEN reject it
    """
    chunks = [b"_" + b"x" * 15] + [b"x" * 16] * 4 + [b"xxxx\x00"]  # 85 bytes
    mocker.patch("escpos.printer.Dummy._read", side_effect=chunks)
    with pytest.raises(ValidationError):
        driver.printer_id("model_name", raise_not_valid=True)


def test_printer_id_usb_array_reads(driver, mocker) -> None:
    """
    GIVEN a dummy printer object
    WHEN _read returns array('B') as pyusb does
    THEN convert it to bytes for both answer kinds
    """
    mocker.patch("escpos.printer.Dummy._read", return_value=array.array("B", b"\x20"))
    assert driver.printer_id("model_id") == b"\x20"

    mocker.patch(
        "escpos.printer.Dummy._read",
        side_effect=[array.array("B", b"_TM-"), array.array("B", b"T88V\x00")],
    )
    assert driver.printer_id("model_name") == b"TM-T88V"


def test_printer_id_log_names_info_and_data(driver, mocker, caplog) -> None:
    """
    GIVEN a dummy printer object
    WHEN the response is not valid
    THEN the error names the queried info and the received bytes
    """
    mocker.patch("escpos.printer.Dummy._read", return_value=b"\x01\x02")
    with caplog.at_level(logging.ERROR):
        driver.printer_id("type_id")
    assert "type_id" in caplog.text
    assert "\\x01\\x02" in caplog.text
