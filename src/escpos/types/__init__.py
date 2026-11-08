# -*- coding: utf-8 -*-
"""Custom types."""

from typing import TypedDict


class ConstTxtStyleClass(TypedDict):
    """Describe type of :py:data:`escpos.constants.TXT_STYLES`."""

    bold: dict[bool, bytes]
    underline: dict[int, bytes]
    size: dict[str, bytes]
    font: dict[str, bytes]
    align: dict[str, bytes]
    invert: dict[bool, bytes]
    color: dict[str, bytes]
    flip: dict[bool, bytes]
    density: dict[int, bytes]
    smooth: dict[bool, bytes]
    height: dict[int, int]
    width: dict[int, int]
