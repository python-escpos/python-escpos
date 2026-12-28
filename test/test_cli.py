"""Test for the CLI"""

import os
import shutil
import tempfile

import pytest
from scripttest import TestFileEnvironment as TFE

import escpos

TEST_DIR = tempfile.mkdtemp() + "/cli-test"

DEVFILE_NAME = "testfile"

DEVFILE = os.path.join(TEST_DIR, DEVFILE_NAME)
CONFIGFILE = "testconfig.yaml"
CONFIG_YAML = f"""
---

printer:
    type: file
    devfile: {DEVFILE}
"""


class TestCLI:
    """Contains setups, teardowns, and tests for CLI"""

    @classmethod
    def setup_class(cls) -> None:
        """Create a config file to read from"""
        with open(CONFIGFILE, "w") as config:
            config.write(CONFIG_YAML)

    @classmethod
    def teardown_class(cls) -> None:
        """Remove config file"""
        os.remove(CONFIGFILE)
        shutil.rmtree(TEST_DIR)

    def setup_method(self) -> None:
        """Create a file to print to and set up env"""
        self.env = TFE(
            base_path=TEST_DIR,
            cwd=os.getcwd(),
        )

        self.default_args = (
            "python-escpos",
            "-c",
            CONFIGFILE,
        )

        fhandle = open(DEVFILE, "a")
        try:
            os.utime(DEVFILE, None)
        finally:
            fhandle.close()

    def teardown_method(self) -> None:
        """Destroy printer file and env"""
        os.remove(DEVFILE)
        self.env.clear()

    def test_cli_help(self) -> None:
        """Test getting help from cli"""
        result = self.env.run("python-escpos", "-h")
        assert not result.stderr
        assert "usage" in result.stdout

    def test_cli_version(self) -> None:
        """Test the version string"""
        result = self.env.run("python-escpos", "version")
        assert not result.stderr
        assert escpos.__version__ == result.stdout.strip()

    def test_cli_version_extended(self) -> None:
        """Test the extended version information"""
        result = self.env.run("python-escpos", "version_extended")
        assert not result.stderr
        assert escpos.__version__ in result.stdout
        # test that additional information on e.g. Serial is printed
        assert "Serial" in result.stdout

    def test_cli_text(self) -> None:
        """Make sure text returns what we sent it"""
        test_text = "this is some text"
        result = self.env.run(
            *(
                self.default_args
                + (
                    "text",
                    "--txt",
                    test_text,
                )
            )
        )
        assert not result.stderr
        assert DEVFILE_NAME in result.files_updated.keys()
        assert (
            result.files_updated[DEVFILE_NAME].bytes == "\x1bt\x00" + test_text + "\n"
        )

    def test_cli_text_invalid_args(self) -> None:
        """Test a failure to send valid arguments"""
        result = self.env.run(
            *(self.default_args + ("text", "--invalid-param", "some data")),
            expect_error=True,
            expect_stderr=True,
        )
        assert result.returncode == 2
        assert "error:" in result.stderr
        assert not result.files_updated

    @pytest.mark.parametrize(
        "args, expected",
        [
            (("cashdraw", "--pin", "2"), b"\x1bp\x0022"),
            (("cashdraw", "--pin", "5"), b"\x1bp\x0122"),
            (("raw", "--msg", "\x1b@"), b"\x1b@"),
            (("set", "--font", "a"), b"\x1bM\x00"),
            (("set", "--font", "B"), b"\x1bM\x01"),
            (("demo", "--text"), b"\x1bt\x00Hello, World!\n\x1bd\x06\x1dV\x00"),
        ],
    )
    def test_cli_sent_bytes(self, args: tuple[str, ...], expected: bytes) -> None:
        """Check what these commands send to the printer"""
        result = self.env.run(*(self.default_args + args))
        assert not result.stderr
        with open(DEVFILE, "rb") as printed:
            assert printed.read() == expected

    def test_cli_cashdraw_without_pin(self) -> None:
        """The pin is a required argument"""
        result = self.env.run(
            *(self.default_args + ("cashdraw",)),
            expect_error=True,
        )
        assert result.returncode == 2
        assert "--pin" in result.stderr

    @pytest.mark.parametrize(
        "demo", [(), ("--qr",), ("--barcodes-a",), ("--barcodes-b",)]
    )
    def test_cli_demo(self, demo: tuple[str, ...]) -> None:
        """Every demo can be printed"""
        self.env.run(*(self.default_args + ("demo",) + demo))
        with open(DEVFILE, "rb") as printed:
            assert printed.read().endswith(b"\x1dV\x00")
