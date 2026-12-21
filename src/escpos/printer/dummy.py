#!/usr/bin/python
#  -*- coding: utf-8 -*-
"""This module contains the implementation of the CupsPrinter printer driver.

:author: python-escpos developers
:organization: `python-escpos <https://github.com/python-escpos>`_
:copyright: Copyright (c) 2012-2023 Bashlinux and python-escpos
:license: MIT
"""

from typing import List

from ..escpos import Escpos


def is_usable() -> bool:
    """Indicate whether this component can be used due to dependencies."""
    return True


class Dummy(Escpos):
    """Dummy printer.

    This class is used for saving commands to a variable, for use in situations where
    there is no need to send commands to an actual printer. This includes
    generating print jobs for later use, or testing output.

    inheritance:

    .. inheritance-diagram:: escpos.printer.Dummy
        :parts: 1

    """

    # _read() returns the last byte sent, not an answer from a printer.
    _printer_id_supported = False

    @staticmethod
    def is_usable() -> bool:
        """Indicate whether this printer class is usable.

        Will return True if dependencies are available.
        Will return False if not.
        """
        return is_usable()

    def __init__(self, *args, **kwargs) -> None:
        """Init with empty output list."""
        Escpos.__init__(self, *args, **kwargs)
        self._output_list: List[bytes] = []

    def _raw(self, msg: bytes) -> None:
        """Print any command sent in raw format.

        :param msg: arbitrary code to be printed
        """
        self._output_list.append(msg)

    def _check_persistent_print_quality_support(self) -> None:
        """Reject device queries because Dummy only echoes its own output."""
        raise NotImplementedError("Persistent print quality requires raw printer replies, unavailable through Dummy")

    def _read(self) -> bytes:
        """Read the last byte of data and return it to the caller."""
        if not self._output_list:
            return b""
        return bytes([self._output_list[-1][-1]])

    @property
    def output(self) -> bytes:
        """Get the data that was sent to this printer."""
        return b"".join(self._output_list)

    def clear(self) -> None:
        """Clear the buffer of the printer.

        This method can be called if you send the contents to a physical printer
        and want to use the Dummy printer for new output.
        """
        del self._output_list[:]

    def close(self) -> None:
        """Close not implemented for Dummy printer."""
        pass
