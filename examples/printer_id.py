# /// script
# requires-python = ">=3.11"
# dependencies = ["python-escpos"]
# [tool.uv.sources]
# python-escpos = { path = "../", editable = true }
# ///
"""Example for reading the printer ID with GS I."""

from typing import get_args

from escpos.escpos import PrinterIdInfo
from escpos.printer import Usb


def main() -> None:
    """Run the example."""
    # Adapt the vendor and product ID to your printer.
    p = Usb(0x0416, 0x5011, profile="TM-T88II")

    for info in get_args(PrinterIdInfo):
        try:
            print(f"{info}: {p.printer_id(info)!r}")
        except Exception as e:  # e.g. a timeout when the printer does not support it
            print(f"{info}: failed ({e!r})")


if __name__ == "__main__":
    main()
