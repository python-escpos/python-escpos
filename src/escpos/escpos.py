#!/usr/bin/python
"""Main class.

This module contains the abstract base class :py:class:`Escpos`.

:author: python-escpos developers
:organization: Bashlinux and `python-escpos <https://github.com/python-escpos>`_
:copyright: Copyright (c) 2012-2017 Bashlinux and python-escpos
:license: MIT
"""

from __future__ import annotations

import logging
import re
import textwrap
import time
import warnings
from abc import ABCMeta, abstractmethod  # abstract base class support
from re import match as re_match
from types import TracebackType
from typing import Any, Literal

import barcode
import qrcode
from barcode.writer import ImageWriter

from escpos.capabilities import get_profile
from escpos.image import EscposImage

from .constants import (BARCODE_FONT_A, BARCODE_FONT_B, BARCODE_FORMATS,
                        BARCODE_HEIGHT, BARCODE_TXT_ABV, BARCODE_TXT_BLW,
                        BARCODE_TXT_BTH, BARCODE_TXT_OFF, BARCODE_TYPES,
                        BARCODE_WIDTH, BUZZER, CD_KICK_2, CD_KICK_5,
                        CD_KICK_DEC_SEQUENCE, CTL_CR, CTL_FF, CTL_LF,
                        CTL_SET_HT, CTL_VT, ESC, GS, HW_INIT, HW_RESET,
                        HW_SELECT, ISO2022_JP_ASCII,
                        ISO2022_JP_JIS_X_0208_1983, KANJI_DEFINE_USER_DEFINED,
                        KANJI_DELETE_USER_DEFINED, KANJI_ENTER_KANJI_MODE,
                        KANJI_EXIT_KANJI_MODE, KANJI_PRINT_MODE,
                        KANJI_SET_CHAR_STYLE, KANJI_SET_ENCODING,
                        KANJI_SET_QUADRUPLE_SIZE, KANJI_SET_SPACING,
                        KANJI_UNDERLINE, LINE_DISPLAY_CLEAR,
                        LINE_DISPLAY_CLOSE, LINE_DISPLAY_OPEN,
                        LINESPACING_FUNCS, LINESPACING_RESET, NUL,
                        PANEL_BUTTON_OFF, PANEL_BUTTON_ON, PAPER_FULL_CUT,
                        PAPER_PART_CUT, PRINTER_ID, PRINTER_ID_BLOCK_FOOTER,
                        PRINTER_ID_BLOCK_HEADER, PRINTER_ID_BLOCK_MAX_SIZE,
                        PRINTER_ID_INFO, PRINTER_ID_SINGLE_BYTE_INFO,
                        QR_ECLEVEL_H, QR_ECLEVEL_L, QR_ECLEVEL_M, QR_ECLEVEL_Q,
                        QR_MICRO, QR_MODEL_1, QR_MODEL_2, RT_MASK_LOWPAPER,
                        RT_MASK_NOPAPER, RT_MASK_OFFLINE, RT_MASK_PAPER,
                        RT_STATUS_ONLINE, RT_STATUS_PAPER, SET_FONT,
                        SET_PRINT_SPEED, SHEET_ROLL_MODE, SHEET_SLIP_MODE,
                        SLIP_EJECT, SLIP_PRINT_AND_EJECT, SLIP_SELECT,
                        TXT_NORMAL, TXT_SIZE, TXT_STYLE)
from .exceptions import (BarcodeCodeError, BarcodeSizeError, BarcodeTypeError,
                         CashDrawerError, ImageWidthError, SetVariableError,
                         TabPosError, ValidationError)
from .magicencode import MagicEncode

logger = logging.getLogger(__name__)

# Remove special characters and whitespaces of the supported barcode names,
# convert to uppercase and map them to their original names.
HW_BARCODE_NAMES = {
    "".join([char for char in name.upper() if char.isalnum()]): name
    for bc_type in BARCODE_TYPES.values()
    for name in bc_type
}
SW_BARCODE_NAMES = {
    "".join([char for char in name.upper() if char.isalnum()]): name for name in barcode.PROVIDED_BARCODES
}

Alignment = Literal["center", "left", "right", "justify"] | str
PrinterIdInfo = Literal[
    "model_id", "type_id", "version_id", "firmware", "manufacturer", "model_name", "serial", "fonts"
]


class Escpos(metaclass=ABCMeta):
    """ESC/POS Printer object.

    This class is the abstract base class for an Esc/Pos-printer. The printer implementations are children of this
    class.
    """

    # device status:
    #   False -> Not initialized
    #   None -> Initialized but not connected
    #   object -> The connection object (Usb(), Serial(), Network(), etc.)
    _device: Literal[False] | Literal[None] | object = False

    #: False when the connection cannot read the answer to ``GS I`` from the printer.
    _printer_id_supported: bool = True

    # sleep time in fragments:
    _sleep_in_fragment_ms: int = 0

    def __init__(self, profile=None, magic_encode_args=None, **kwargs) -> None:
        """Initialize ESCPOS Printer.

        :param profile: Printer profile
        """
        self.profile = get_profile(profile)
        self.magic = MagicEncode(self, **(magic_encode_args or {}))
        # Track the value of the current font.
        self._font: str | None = None
        self.kanji_encoding: str | None = None

    def __del__(self):
        """Call self.close upon deletion."""
        self.close()

    @property
    def device(self) -> Literal[None] | object:
        """Implements a self-open mechanism.

        An attempt to get the property before open the connection
        will cause the connection to open.
        """
        if self._device is False:
            # Open device if not previously opened
            self._device = None  # None -> Initialized
            self.open()
        return self._device

    @device.setter
    def device(self, new_device: Literal[False] | Literal[None] | object):
        self._device = new_device

    def open(self):
        """Open a printer device/connection."""
        pass

    def close(self):
        """Close a printer device/connection."""
        pass

    @abstractmethod
    def _raw(self, msg: bytes) -> None:
        """Send raw data to the printer.

        This function has to be individually implemented by the implementations.

        :param msg: message string to be sent to the printer
        """
        pass

    def _read(self) -> bytes:
        """Read from printer.

        Returns a NotImplementedError if the instance of the class doesn't override this method.
        :raises NotImplementedError
        """
        raise NotImplementedError()

    def set_sleep_in_fragment(self, sleep_time_ms: int) -> None:
        """Configure the currently active sleep time after sending a fragment.

        If during printing an image an issue like "USBTimeoutError: [Errno 110]
        Operation timed out" occurs, setting this value to roughly 300
        milliseconds can help resolve the issue.

        :param sleep_time_ms: sleep time in milliseconds
        """
        self._sleep_in_fragment_ms = sleep_time_ms

    def _sleep_in_fragment(self) -> None:
        """Sleeps the preconfigured time after sending a fragment."""
        time.sleep(self._sleep_in_fragment_ms / 1000)

    def image(
        self,
        img_source,
        high_density_vertical: bool = True,
        high_density_horizontal: bool = True,
        impl: str = "bitImageRaster",
        fragment_height: int = 72,
        center: bool = False,
    ) -> None:
        """Print an image.

        You can select whether the printer should print in high density or not. The default value is high density.
        When printing in low density, the image will be stretched.

        Esc/Pos supplies several commands for printing. This function supports three of them. Please try to vary the
        implementations if you have any problems. For example the printer `IT80-002` will have trouble aligning
        images that are not printed in Column-mode.

        The available printing implementations are:

            * `bitImageRaster`: prints with the `GS v 0`-command
            * `graphics`: prints with the `GS ( L`-command
            * `bitImageColumn`: prints with the `ESC *`-command

        When trying to center an image make sure you have initialized the printer with a valid profile, that
        contains a media width pixel field. Otherwise the centering will have no effect.

        :param img_source: PIL image or filename to load: `jpg`, `gif`, `png` or `bmp`
        :param high_density_vertical: print in high density in vertical direction *default:* True
        :param high_density_horizontal: print in high density in horizontal direction *default:* True
        :param impl: choose image printing mode between `bitImageRaster`, `graphics` or `bitImageColumn`
        :param fragment_height: Images taller than this are sent in fragments of this many rows, which keeps
            each fragment small for the printer's receive buffer. The sleep set with
            :meth:`.set_sleep_in_fragment()` runs after each fragment. Does not apply to `bitImageColumn`.
            *default:* 72
        :param center: Center image horizontally *default:* False

        """
        im = EscposImage(img_source)

        if im.height > fragment_height and impl != "bitImageColumn":
            # Dither the whole image once, so the dithering does not restart
            # at the top of each fragment and leave a line there.
            fragments = EscposImage(im.dithered()).split(fragment_height)
            for fragment in fragments:
                self.image(
                    fragment,
                    high_density_vertical=high_density_vertical,
                    high_density_horizontal=high_density_horizontal,
                    impl=impl,
                    fragment_height=fragment_height,
                    center=center,
                )
                self._sleep_in_fragment()
            return

        try:
            max_width = int(self.profile.profile_data["media"]["width"]["pixels"])

            if im.width > max_width:
                raise ImageWidthError(f"{im.width} > {max_width}")

            if center:
                im.center(max_width)
        except (KeyError, TypeError, ValueError):
            # If the printer's pixel width is missing, None, or cannot be
            # converted to an int, print anyways...
            if center:
                logger.warning(
                    "The media.width.pixel field of the printer profile is not set. "
                    "The center flag will have no effect."
                )

        if impl == "bitImageRaster":
            # GS v 0, raster format bit image
            density_byte = (0 if high_density_horizontal else 1) + (0 if high_density_vertical else 2)
            header = (
                GS
                + b"v0"
                + bytes((density_byte,))
                + im.width_bytes.to_bytes(2, "little")
                + im.height.to_bytes(2, "little")
            )
            self._raw(header + im.to_raster_format())

        if impl == "graphics":
            # GS ( L raster format graphics
            img_header = im.width.to_bytes(2, "little") + im.height.to_bytes(2, "little")
            tone = b"0"
            colors = b"1"
            ym = b"\x01" if high_density_vertical else b"\x02"
            xm = b"\x01" if high_density_horizontal else b"\x02"
            header = tone + xm + ym + colors + img_header
            raster_data = im.to_raster_format()
            self._image_send_graphics_data(b"0", b"p", header + raster_data)
            self._image_send_graphics_data(b"0", b"2", b"")

        if impl == "bitImageColumn":
            # ESC *, column format bit image
            density_byte = (1 if high_density_horizontal else 0) + (32 if high_density_vertical else 0)
            header = ESC + b"*" + density_byte.to_bytes() + im.width.to_bytes(2, "little")
            outp = [LINESPACING_FUNCS[180] + int.to_bytes(0)]  # Set line-feed to 0
            for blob in im.to_column_format(high_density_vertical):
                outp.append(header + blob + b"\n")
            outp.append(LINESPACING_RESET)  # Reset line-feed size
            self._raw(b"".join(outp))

    def _image_send_graphics_data(self, m, fn, data) -> None:
        """Calculate and send correct data length for `GS ( L`.

        :param m: Modifier//variant for function. Usually '0'
        :param fn: Function number to use, as byte
        :param data: Data to send
        """
        header = (len(data) + 2).to_bytes(2, "little")
        self._raw(GS + b"(L" + header + m + fn + data)

    def qr(
        self,
        content,
        ec=QR_ECLEVEL_L,
        size=3,
        model=QR_MODEL_2,
        native=False,
        center=False,
        impl=None,
        image_arguments: dict | None = None,
    ) -> None:
        """Print QR Code for the provided string.

        :param content: The content of the code. Numeric data will be more efficiently compacted.
        :param ec: Error-correction level to use. One of QR_ECLEVEL_L (default), QR_ECLEVEL_M, QR_ECLEVEL_Q or
            QR_ECLEVEL_H.
            Higher error correction results in a less compact code.
        :param size: Pixel size to use. Must be 1-16 (default 3)
        :param model: QR code model to use. Must be one of QR_MODEL_1, QR_MODEL_2 (default) or QR_MICRO (not supported
            by all printers).
        :param native: True to render the code on the printer, False to render the code as an image and send it to the
            printer (Default)
        :param center: Centers the code. With native, the alignment is reset to left afterwards. *default:* False
        :param impl: Image-printing-implementation, refer to :meth:`.image()` for details
        :param image_arguments: arguments passed to :meth:`.image()`.
            If `impl` is set, it overwrites the value in `image_arguments`.
            `center` is only used if `image_arguments` does not contain it.
        """
        # Basic validation
        if ec not in [QR_ECLEVEL_L, QR_ECLEVEL_M, QR_ECLEVEL_H, QR_ECLEVEL_Q]:
            raise ValueError("Invalid error correction level")
        if not 1 <= size <= 16:
            raise ValueError("Invalid block size (must be 1-16)")
        if model not in [QR_MODEL_1, QR_MODEL_2, QR_MICRO]:
            raise ValueError("Invalid QR model (must be one of QR_MODEL_1, QR_MODEL_2, QR_MICRO)")
        if content == "":
            # Handle edge case by printing nothing.
            return
        if not native:
            # impl is deprecated in favor of image_arguments
            if impl:
                warnings.warn(
                    "Parameter impl is deprecated in favor of image_arguments and will be dropped in a future release.",
                    DeprecationWarning,
                )
            # assemble arguments for image
            if not image_arguments:
                image_arguments = {}
            if impl:
                image_arguments["impl"] = impl
            if "center" not in image_arguments:
                image_arguments["center"] = center
            # Map ESC/POS error correction levels to python 'qrcode' library constant and render to an image
            if model != QR_MODEL_2:
                raise ValueError("Invalid QR model for qrlib rendering (must be QR_MODEL_2)")
            python_qr_ec = {
                QR_ECLEVEL_H: qrcode.constants.ERROR_CORRECT_H,
                QR_ECLEVEL_L: qrcode.constants.ERROR_CORRECT_L,
                QR_ECLEVEL_M: qrcode.constants.ERROR_CORRECT_M,
                QR_ECLEVEL_Q: qrcode.constants.ERROR_CORRECT_Q,
            }
            qr_code = qrcode.QRCode(version=None, box_size=size, border=1, error_correction=python_qr_ec[ec])
            qr_code.add_data(content)
            qr_code.make(fit=True)
            qr_img = qr_code.make_image()
            im = qr_img._img.convert("RGB")

            # Convert the RGB image in printable image
            self.text("\n")
            self.image(im, **image_arguments)
            self.text("\n")
            self.text("\n")
            return

        if center:
            self._raw(TXT_STYLE["align"]["center"])

        # Native 2D code printing
        cn = b"1"  # Code type for QR code
        # Select model: 1, 2 or micro.
        self._send_2d_code_data(int.to_bytes(65), cn, (48 + model).to_bytes() + int.to_bytes(0))
        # Set dot size.
        self._send_2d_code_data(int.to_bytes(67), cn, size.to_bytes())
        # Set error correction level: L, M, Q, or H
        self._send_2d_code_data(int.to_bytes(69), cn, (48 + ec).to_bytes())
        # Send content & print
        self._send_2d_code_data(int.to_bytes(80), cn, content.encode("utf-8"), b"0")
        self._send_2d_code_data(int.to_bytes(81), cn, b"", b"0")

        if center:
            self._raw(TXT_STYLE["align"]["left"])

    def _send_2d_code_data(self, fn, cn, data, m=b"") -> None:
        """Calculate and send correct data length for`GS ( k`.

        :param fn: Function to use.
        :param cn: Output code type. Affects available data.
        :param data: Data to send.
        :param m: Modifier/variant for function. Often '0' where used.
        """
        if len(m) > 1 or len(cn) != 1 or len(fn) != 1:
            raise ValueError("cn and fn must be one byte each.")
        header = (len(data) + len(m) + 2).to_bytes(2, "little")
        self._raw(GS + b"(k" + header + cn + fn + m + data)

    def charcode(self, code: str = "AUTO") -> None:
        """Set Character Code Table.

        Switches to the given code page of the printer profile and keeps using it.
        The control sequence is sent immediately if the code page changes.
        If you set the variable code to ``AUTO`` it will try to automatically guess the
        right code page.
        (This is the standard behavior.)

        :param code: name of the code page as listed in the printer profile, or ``AUTO``
        :raises KeyError: if the code page is not part of the printer profile
        """
        if code.upper() == "AUTO":
            self.magic.force_encoding(False)
        else:
            self.magic.force_encoding(code)

    @staticmethod
    def check_barcode(bc: str, code: str):
        """Check if barcode is OK.

        This method checks if the barcode is in the proper format.
        The validation concerns the barcode length and the set of characters, but won't compute/validate any checksum.
        The full set of requirement for each barcode type is available in the ESC/POS documentation.

        As an example, using EAN13, the barcode `123456789012` will be correct, because it can be rendered by the
        printer. But it does not suit the EAN13 standard, because the checksum digit is missing. Adding a wrong
        checksum in the end will also be considered correct, but adding a letter won't (EAN13 is numeric only).

        .. todo:: Add a method to compute the checksum for the different standards

        .. todo:: For fixed-length standards with mandatory checksum (EAN, UPC),
            compute and add the checksum automatically if missing.

        :param bc: barcode format, see :py:meth:`.barcode()`
        :param code: alphanumeric data to be printed as bar code, see :py:meth:`.barcode()`
        :return: bool
        """
        if bc not in BARCODE_FORMATS:
            return False

        bounds, regex = BARCODE_FORMATS[bc]
        return any(bound[0] <= len(code) <= bound[1] for bound in bounds) and re_match(regex, code)

    def _dpi(self) -> int:
        """Printer's DPI resolution."""
        try:
            dpi = int(self.profile.profile_data["media"]["dpi"])
        except (KeyError, TypeError, ValueError):
            # Calculate the printer's DPI from the width info of the profile.
            try:
                px = self.profile.profile_data["media"]["width"]["pixels"]
                mm = self.profile.profile_data["media"]["width"]["mm"]
                mm -= 10  # paper width minus margin =~ printable area
                dpi = int(px / (mm / 25.4))
            except (KeyError, TypeError, ZeroDivisionError):
                # Value on error.
                dpi = 180
                logger.warning("No printer's DPI info was found: Defaulting to %s.", dpi)
            self.profile.profile_data["media"]["dpi"] = dpi
        return dpi

    def barcode(
        self,
        code,
        bc,
        height: int = 64,
        width: int = 3,
        pos: str = "BELOW",
        font: str = "A",
        align_ct: bool = True,
        function_type=None,
        check: bool = True,
        force_software: bool | str = False,
    ) -> None:
        """Print barcode.

        Automatic hardware|software barcode renderer according to the printer capabilities.

        Defaults to hardware barcode and its format types if supported.
        Automatically switches to software barcode renderer if hardware does not
        support a barcode type that is supported by software. (e.g. JAN, ISSN, etc.).

        Set force_software=True to force the software renderer according to the profile.
        Set force_software=graphics|bitImageColumn|bitImageRaster to specify a renderer.

        Ignores caps, special chars and whitespaces in barcode type names.
        So "EAN13", "ean-13", "Ean_13", "EAN 13" are all accepted.

        :param code: alphanumeric data to be printed as bar code (payload).

        :param bc: barcode format type (EAN13, CODE128, JAN, etc.).

        :param height: barcode module height (in printer dots), has to be between 1 and 255.
            *default*: 64

        :param width: barcode module width (in printer dots), has to be between 2 and 6.
            *default*: 3

        :param pos: text position (ABOVE, BELOW, BOTH, OFF) relative to the barcode
            (ignored in software renderer).
            *default*: BELOW

        :param font: select font A or B (ignored in software renderer).
            *default*: A

        :param align_ct: If *True*, center the barcode.
            *default*: True

        :param function_type: ESCPOS function type A or B. None to use the first type that
            knows the barcode format, trying A before B. The profile is not considered
            (ignored in software renderer).
            *default*: None

        :param check: If *True*, checks that the code meets the requirements of the barcode type.
            *default*: True

        :param force_software: If *True*, force the use of software barcode renderer from profile.
            If *"graphics", "bitImageColumn" or "bitImageRaster"*, force the use of specific renderer.

        :raises: :py:exc:`~escpos.exceptions.BarcodeCodeError`,
                 :py:exc:`~escpos.exceptions.BarcodeTypeError`

        .. note::
            Get all supported formats at:
              - Hardware: :py:const:`~escpos.constants.BARCODE_FORMATS`
              - Software:
                `Python barcode documentation <https://python-barcode.readthedocs.io/en/stable/supported-formats.html>`_
        """
        hw_modes = ["barcodeA", "barcodeB"]
        sw_modes = ["graphics", "bitImageColumn", "bitImageRaster"]
        capable = {
            "hw": [mode for mode in hw_modes if self.profile.supports(mode)] or None,
            "sw": [mode for mode in sw_modes if self.profile.supports(mode)] or None,
        }
        if (not capable["hw"] and not capable["sw"]) or (not capable["sw"] and force_software):
            raise BarcodeTypeError(
                f"""Profile {self.profile.profile_data["name"]} - hw barcode: {capable["hw"]}, sw barcode: {
                    capable["sw"]
                }"""
            )

        bc_alnum = "".join([char for char in bc.upper() if char.isalnum()])
        capable_bc = {
            "hw": HW_BARCODE_NAMES.get(bc_alnum),
            "sw": SW_BARCODE_NAMES.get(bc_alnum),
        }
        if not any([*capable_bc.values()]):
            raise BarcodeTypeError(f"Not supported or wrong barcode name {bc}.")

        if force_software or not capable["hw"] or not capable_bc["hw"]:
            # based on earlier checks, we require that software mode is not None
            assert capable["sw"] is not None
            # Select the best possible capable render mode
            impl = capable["sw"][0]
            if force_software in capable["sw"] and isinstance(force_software, str):
                # Force to a specific mode
                impl = force_software
            logger.info("Using %s software barcode renderer", impl)
            # Set barcode type
            bc = capable_bc["sw"] or bc
            # Get mm per point of the printer
            mmxpt = 25.4 / self._dpi()
            self._sw_barcode(
                bc,
                code,
                impl=impl,
                module_height=height * mmxpt,
                module_width=width * mmxpt,
                text_distance=3,  # TODO: _hw_barcode() size equivalence
                font_size=9,  # TODO: _hw_barcode() size equivalence
                center=align_ct,
            )
            return

        logger.info("Using hardware barcode renderer")
        bc = capable_bc["hw"] or bc
        self._hw_barcode(code, bc, height, width, pos, font, align_ct, function_type, check)

    def _hw_barcode(
        self,
        code: str,
        bc: str,
        height: int = 64,
        width: int = 3,
        pos: str = "BELOW",
        font: str = "A",
        align_ct: bool = True,
        function_type: str | None = None,
        check: bool = True,
    ) -> None:
        """Print Barcode.

        This method allows to print barcodes. The rendering of the barcode is done by the printer and therefore has to
        be supported by the unit. By default, this method will check whether your barcode text is correct, that is
        the characters and lengths are supported by ESCPOS. Call the method with `check=False` to disable the check, but
        note that uncorrect barcodes may lead to unexpected printer behaviour.
        There are two forms of the barcode function. Type A is default but has fewer barcodes,
        while type B has some more to choose from.

        Use the parameters `height` and `width` for adjusting of the barcode size. Please take notice that the barcode
        will not be printed if it is outside of the printable area. (Which should be impossible with this method, so
        this information is probably more useful for debugging purposes.)

        .. todo:: On TM-T88II width from 1 to 6 is accepted. Try to acquire command reference and correct the code.
        .. todo:: Supplying pos does not have an effect for every barcode type. Check and document for which types this
                  is true.

        If you do not want to center the barcode you can call the method with `align_ct=False`, which will disable
        automatic centering. Please note that when you use center alignment, then the alignment of text will be changed
        automatically to centered. You have to manually restore the alignment if necessary.

        :param code: alphanumeric data to be printed as bar code
        :param bc: barcode format, possible values are for type A are:

            * UPC-A
            * UPC-E
            * EAN13
            * EAN8
            * CODE39
            * ITF
            * NW7

            Possible values for type B:

            * All types from function type A
            * CODE93
            * CODE128
            * GS1-128
            * GS1 DataBar Omnidirectional
            * GS1 DataBar Truncated
            * GS1 DataBar Limited
            * GS1 DataBar Expanded

            If none is specified, the method raises :py:exc:`~escpos.exceptions.BarcodeTypeError`.
        :param height: barcode height, has to be between 1 and 255
            *default*: 64
        :param width: barcode width, has to be between 2 and 6
            *default*: 3
        :param pos: where to place the text relative to the barcode, *default*: BELOW

            * ABOVE
            * BELOW
            * BOTH
            * OFF

        :param font: select font (see ESC/POS-documentation, the device often has two fonts), *default*: A

            * A
            * B

        :param align_ct: If this parameter is True the barcode will be centered. Otherwise no alignment command will be
                         issued.

        :param function_type: Choose between ESCPOS function type A or B,
            depending on printer support and desired barcode. If not given,
            the printer will attempt to automatically choose the correct
            function based on the current profile.
            *default*: A

        :param check: If this parameter is True, the barcode format will be checked to ensure it meets the bc
            requirements as definged in the ESC/POS documentation. See :py:meth:`.check_barcode()`
            for more information. *default*: True.

        :raises: :py:exc:`~escpos.exceptions.BarcodeSizeError`,
                 :py:exc:`~escpos.exceptions.BarcodeTypeError`,
                 :py:exc:`~escpos.exceptions.BarcodeCodeError`
        """
        # If function_type is specified, otherwise use guessing.
        ft_guess = [ft for ft in ["A", "B"] if bc in BARCODE_TYPES.get(ft, {"": b""})]
        ft_guess = ft_guess or [""]
        function_type = function_type or ft_guess[0]

        if not function_type or not BARCODE_TYPES.get(function_type.upper()):
            raise BarcodeTypeError(f"Barcode '{bc}' not valid for barcode function type {function_type}")
        bc_types = BARCODE_TYPES[function_type.upper()]

        if check and not self.check_barcode(bc, code):
            raise BarcodeCodeError(f"Barcode '{code}' not in a valid format for type '{bc}'")

        # Align Bar Code()
        if align_ct:
            self._raw(TXT_STYLE["align"]["center"])
        # Height
        if 1 <= height <= 255:
            self._raw(BARCODE_HEIGHT + height.to_bytes())
        else:
            raise BarcodeSizeError(f"height = {height}")
        # Width
        if 2 <= width <= 6:
            self._raw(BARCODE_WIDTH + width.to_bytes())
        else:
            raise BarcodeSizeError(f"width = {width}")
        # Font
        if font.upper() == "B":
            self._raw(BARCODE_FONT_B)
        else:  # DEFAULT FONT: A
            self._raw(BARCODE_FONT_A)
        # Position
        if pos.upper() == "OFF":
            self._raw(BARCODE_TXT_OFF)
        elif pos.upper() == "BOTH":
            self._raw(BARCODE_TXT_BTH)
        elif pos.upper() == "ABOVE":
            self._raw(BARCODE_TXT_ABV)
        else:  # DEFAULT POSITION: BELOW
            self._raw(BARCODE_TXT_BLW)

        self._raw(bc_types[bc.upper()])

        if function_type.upper() == "B":
            self._raw(len(code).to_bytes())

        # Print Code
        if code:
            self._raw(code.encode())
        else:
            raise BarcodeCodeError()

        if function_type.upper() == "A":
            self._raw(NUL)

    def _sw_barcode(
        self,
        barcode_type: str,
        data: str,
        impl: str = "bitImageColumn",
        module_height: int | float = 5,
        module_width: int | float = 0.2,
        text_distance: int | float = 5,
        font_size: int = 10,
        center: bool = True,
    ):
        """Print Barcode.

        This method allows to print barcodes. The rendering of the barcode is done by
        the `barcode` library and sent to the printer as image through one of the
        printer's supported implementations: graphics, bitImageColumn or bitImageRaster.

        :param barcode_type: barcode format, possible values are:
            * ean8
            * ean8-guard
            * ean13
            * ean13-guard
            * ean
            * gtin
            * ean14
            * jan
            * upc
            * upca
            * isbn
            * isbn13
            * gs1
            * isbn10
            * issn
            * code39
            * pzn
            * code128
            * itf
            * gs1_128
            * codabar
            * nw-7

        :param data: alphanumeric data to be printed as bar code (payload).

        :param impl: image printing mode:
            * graphics
            * bitImageColumn
            * bitImageRaster

        :param module_height: barcode module height (in mm).

        :param module_width: barcode module width (in mm).

        :param text_distance: distance from the barcode to the code text (in mm).

        :param font_size: font size of the code text (in dots).

        :param center: center the barcode.
        """
        image_writer = ImageWriter()

        # Check if barcode type exists
        if barcode_type not in barcode.PROVIDED_BARCODES:
            raise BarcodeTypeError(f"Barcode type {barcode_type} not supported by software barcode renderer")

        # Render the barcode
        barcode_class = barcode.get_barcode_class(barcode_type)
        my_code = barcode_class(data, writer=image_writer)

        my_code.render(
            writer_options={
                "module_height": module_height,
                "module_width": module_width,
                "quiet_zone": 0,  # horizontal padding
                "text_distance": text_distance,
                "font_size": font_size,
                "dpi": self._dpi(),  # Image dpi has to match the printer's dpi
            }
        )

        # Retrieve the Pillow image and print it
        image = my_code.writer._image
        self.image(image, impl=impl, center=center)

    def text(self, txt: str) -> None:
        """Print alpha-numeric text.

        The text has to be encoded in the currently selected code page.
        The input text has to be encoded in Unicode.

        :param txt: text to be printed
        :raises: :py:exc:`~escpos.exceptions.TextError`
        """
        self.magic.write(str(txt))

    def textln(self, txt: str = "") -> None:
        """Print alpha-numeric text with a newline.

        The text has to be encoded in the currently selected code page.
        The input text has to be encoded in Unicode.

        :param txt: text to be printed with a newline
        :raises: :py:exc:`~escpos.exceptions.TextError`
        """
        self.text(f"{txt}\n")

    def ln(self, count: int = 1) -> None:
        """Print a newline or more.

        :param count: number of newlines to print
        :raises: :py:exc:`ValueError` if count < 0
        """
        if count < 0:
            raise ValueError("Count cannot be lesser than 0")
        if count > 0:
            self.text("\n" * count)

    def block_text(self, txt, font="0", columns=None) -> None:
        """Print text wrapped to specific columns.

        Text has to be encoded in Unicode.

        :param txt: text to be printed
        :param font: font used to look up the wrapping column count when
            ``columns`` is not set, can be :code:`a` or :code:`b`. This does
            not switch the active printer font; call ``set(font=...)`` or
            ``set_with_default(font=...)`` first when the printed text should
            use a different font.
        :param columns: amount of columns. Overrides the profile column count
            looked up from ``font`` when set.
        :return: None
        """
        col_count = self.profile.get_columns(font) if columns is None else columns
        self.text(textwrap.fill(txt, col_count))

    @staticmethod
    def _justify(txt: str, width: int) -> str:
        """Justify-text on left AND right sides by padding spaces.

        code by: Georgina Skibinski https://stackoverflow.com/a/66087666
        suggested by agordon @https://github.com/python-escpos/python-escpos/pull/652
        """
        prev_txt = txt
        while (length := width - len(txt)) > 0:
            txt = re.sub(r"(\s+)", r"\1 ", txt, count=length)
            if txt == prev_txt:
                break
        return txt.rjust(width)

    def _padding(
        self,
        text: str,
        width: int,
        align: Alignment = "center",
    ) -> str:
        """Add fill space to meet the width.

        The align parameter sets the alignment of the text in space.
        """
        align = align.lower()
        if align == "center":
            text = f"{text:^{width}}"
        elif align == "left":
            text = f"{text:<{width}}"
        elif align == "right":
            text = f"{text:>{width}}"
        elif align == "justify":
            text = self._justify(text, width)
        else:
            raise ValueError("Expected a valid alignment: center|left|right|justify")

        return text

    @staticmethod
    def _truncate(text: str, width: int, placeholder: str = ".") -> str:
        """Truncate an string at a max width or leave it untouched.

        Add a placeholder at the end of the output text if it has been truncated.
        """
        ph_len = len(placeholder)
        max_len = width - ph_len
        return f"{text[:max_len]}{placeholder}" if len(text) > width else text

    @staticmethod
    def _repeat_last(iterable, max_iterations: int = 1000):
        """Iterate over the items of a list repeating the last one until max_iterations."""
        i = 0
        while i < max_iterations:
            try:
                yield iterable[i]
            except IndexError:
                yield iterable[-1]
            i += 1

    def _rearrange_into_cols(self, text_list: list, widths: list[int]) -> list:
        """Wrap and convert a list of strings into an array of text columns.

        Set the width of each column by passing a list of widths.
        Wrap if possible and|or truncate strings longer than its column width.
        Reorder the wrapped items into an array of text columns.
        """
        n_cols = len(text_list)
        wrapped = [textwrap.wrap(text, widths[i], break_long_words=False) for i, text in enumerate(text_list)]
        max_len = max(0, *[len(text_group) for text_group in wrapped])
        text_colums = []
        for i in range(max_len):
            row = ["" for _ in range(n_cols)]
            for j, item in enumerate(wrapped):
                if i in range(len(item)):
                    row[j] = self._truncate(item[i], widths[j])
            text_colums.append(row)
        return text_colums

    def _add_padding_into_cols(
        self,
        text_list: list[str],
        widths: list[int],
        align: list[Alignment],
    ) -> list:
        """Add padding, width and alignment into the items of a list of strings."""
        return [self._padding(text, widths[i], align[i]) for i, text in enumerate(text_list)]

    def software_columns(
        self,
        text_list: list,
        widths: list[int] | int,
        align: list[Alignment] | Alignment,
    ) -> None:
        """Print a list of strings arranged horizontally in columns.

        :param text_list: list of strings, each item in the list will be printed as a column.

        :param widths: width of each column by passing a list of widths,
            or a single total width to arrange columns of the same size.
            If the list of width items is shorter than the list of strings then
            the last width of the list will be applied till the last string (column).

        :param align: alignment of the text into each column by passing a list of alignments,
            or a single alignment for all the columns.
            If the list of alignment items is shorter than the list of strings then
            the last alignment of the list will be applied till the last string (column).
        """
        if not all([text_list, widths, align]):
            raise TypeError("Value can't be of type None")

        n_cols = len(text_list)

        if isinstance(widths, int):
            # Round down, so that a row is never wider than the total width.
            widths = [widths // n_cols]
        widths = list(self._repeat_last(widths, max_iterations=n_cols))

        if isinstance(align, str):
            align = [align]
        align = list(self._repeat_last(align, max_iterations=n_cols))

        columns = self._rearrange_into_cols(text_list, widths)
        for row in columns:
            padded = self._add_padding_into_cols(row, widths, align)
            self.textln("".join(padded))

    def set(
        self,
        align: str | None = None,
        font: str | None = None,
        bold: bool | None = None,
        underline: int | None = None,
        width: int | None = None,
        height: int | None = None,
        density: int | None = None,
        invert: bool | None = None,
        smooth: bool | None = None,
        flip: bool | None = None,
        normal_textsize: bool | None = None,
        double_width: bool | None = None,
        double_height: bool | None = None,
        custom_size: bool | None = None,
    ) -> None:
        """Set text properties by sending them to the printer.

        If a value for a parameter is not supplied, nothing is sent
        for this type of format.

        :param align: horizontal position for text, possible values are:

            * 'center'
            * 'left'
            * 'right'

        :param font: font given as an integer index of the profile, or one of the
            special values 'a' or 'b', referring to fonts 0 and 1.
        :param bold: text in bold
        :param underline: underline mode for text, decimal range 0-2
        :param normal_textsize: switch to normal text size if True
        :param double_height: doubles the height of the text
        :param double_width: doubles the width of the text
        :param custom_size: uses custom size specified by width and height
            parameters. Cannot be used with double_width or double_height.
        :param width: requires custom_size=True, text width multiplier when custom_size is used, decimal range 1-8
        :param height: requires custom_size=True, text height multiplier when custom_size is used, decimal range 1-8
        :param density: print density, value from 0-8, if something else is supplied the density remains unchanged
        :param invert: True enables white on black printing
        :param smooth: True enables text smoothing. Effective on 4x4 size text and larger
        :param flip: True enables upside-down printing
        """
        if custom_size:
            if isinstance(width, int) and isinstance(height, int) and 1 <= width <= 8 and 1 <= height <= 8:
                size_byte = TXT_STYLE["width"][width] + TXT_STYLE["height"][height]
                self._raw(TXT_SIZE + size_byte.to_bytes())
            else:
                raise SetVariableError()
        elif normal_textsize or double_height or double_width:
            self._raw(TXT_NORMAL)
            if double_width and double_height:
                self._raw(TXT_STYLE["size"]["2x"])
            elif double_width:
                self._raw(TXT_STYLE["size"]["2w"])
            elif double_height:
                self._raw(TXT_STYLE["size"]["2h"])
            else:
                self._raw(TXT_STYLE["size"]["normal"])
        else:
            # no text size handling requested
            pass

        if flip is not None:
            self._raw(TXT_STYLE["flip"][flip])
        if smooth is not None:
            self._raw(TXT_STYLE["smooth"][smooth])
        if bold is not None:
            self._raw(TXT_STYLE["bold"][bold])
        if underline is not None:
            self._raw(TXT_STYLE["underline"][underline])
        if font is not None and font != self._font:
            self._raw(SET_FONT(self.profile.get_font(font).to_bytes()))
            self._font = font
            # Force a fresh code page selection as required by some printer
            # models (confirmed: NT-5890K).
            self.magic.reset_encoding()
        if align is not None:
            self._raw(TXT_STYLE["align"][align])

        if density is not None and density >= 0 and density < 9:
            self._raw(TXT_STYLE["density"][density])

        if invert is not None:
            self._raw(TXT_STYLE["invert"][invert])

    def set_with_default(
        self,
        align: str | None = "left",
        font: str | None = "a",
        bold: bool | None = False,
        underline: int | None = 0,
        width: int | None = 1,
        height: int | None = 1,
        density: int | None = 9,
        invert: bool | None = False,
        smooth: bool | None = False,
        flip: bool | None = False,
        double_width: bool | None = False,
        double_height: bool | None = False,
        custom_size: bool | None = False,
    ) -> None:
        """Set default text properties by sending them to the printer.

        This function has the behavior of the `set()`-method from before
        version 3.
        If a parameter to this method is not supplied, a default value
        will be sent.
        Otherwise this method forwards the values to the
        :py:meth:`escpos.Escpos.set()`.

        :param align: horizontal position for text, possible values are:

            * 'center'
            * 'left'
            * 'right'

            *default*: 'left'

        :param font: font given as an integer index of the profile, or one of the
            special values 'a' or 'b', referring to fonts 0 and 1.
        :param bold: text in bold, *default*: False
        :param underline: underline mode for text, decimal range 0-2,  *default*: 0
        :param double_height: doubles the height of the text
        :param double_width: doubles the width of the text
        :param custom_size: uses custom size specified by width and height
            parameters. Cannot be used with double_width or double_height.
        :param width: text width multiplier when custom_size is used, decimal range 1-8,  *default*: 1
        :param height: text height multiplier when custom_size is used, decimal range 1-8, *default*: 1
        :param density: print density, value from 0-8, if something else is supplied the density remains unchanged
        :param invert: True enables white on black printing, *default*: False
        :param smooth: True enables text smoothing. Effective on 4x4 size text and larger, *default*: False
        :param flip: True enables upside-down printing, *default*: False
        """
        normal_textsize = not custom_size and not double_width and not double_height
        self.set(
            align=align,
            font=font,
            bold=bold,
            underline=underline,
            width=width,
            height=height,
            density=density,
            invert=invert,
            smooth=smooth,
            flip=flip,
            normal_textsize=normal_textsize,
            double_width=double_width,
            double_height=double_height,
            custom_size=custom_size,
        )

    def line_spacing(self, spacing: int | None = None, divisor: int = 180) -> None:
        """Set line character spacing.

        If no spacing is given, we reset it to the default.

        There are different commands for setting the line spacing, using
        a different denominator:

        '+'' line_spacing/360 of an inch, 0 <= line_spacing <= 255
        '3' line_spacing/180 of an inch, 0 <= line_spacing <= 255
        'A' line_spacing/60 of an inch, 0 <= line_spacing <= 85

        Some printers may not support all of them. The most commonly
        available command (using a divisor of 180) is chosen.
        """
        if spacing is None:
            self._raw(LINESPACING_RESET)
            return

        if divisor not in LINESPACING_FUNCS:
            raise ValueError("divisor must be either 360, 180 or 60")
        if divisor in [360, 180] and (not (0 <= spacing <= 255)):
            raise ValueError("spacing must be a int between 0 and 255 when divisor is 360 or 180")
        if divisor == 60 and (not (0 <= spacing <= 85)):
            raise ValueError("spacing must be a int between 0 and 85 when divisor is 60")

        self._raw(LINESPACING_FUNCS[divisor] + spacing.to_bytes())

    def cut(self, mode: str = "FULL", feed: bool = True) -> None:
        """Cut paper.

        Without any arguments the paper will be cut completely. With 'mode=PART' a partial cut will
        be attempted. Note however, that not all models can do a partial cut. See the documentation of
        your printer for details.

        :param mode: set to 'PART' for a partial cut. Ignored if `feed` is False. default: 'FULL'
        :param feed: print and feed before cutting. default: true
        :raises ValueError: if mode not in ('FULL', 'PART')
        """
        if not feed:
            self._raw(GS + b"V" + int.to_bytes(66) + b"\x00")
            return

        self.print_and_feed(6)

        mode = mode.upper()
        if mode not in ("FULL", "PART"):
            raise ValueError("Mode must be one of ('FULL', 'PART')")

        if mode == "PART":
            if self.profile.supports("paperPartCut"):
                self._raw(PAPER_PART_CUT)
            elif self.profile.supports("paperFullCut"):
                self._raw(PAPER_FULL_CUT)
        elif mode == "FULL":
            if self.profile.supports("paperFullCut"):
                self._raw(PAPER_FULL_CUT)
            elif self.profile.supports("paperPartCut"):
                self._raw(PAPER_PART_CUT)

    def cashdraw(self, pin) -> None:
        """Send pulse to kick the cash drawer.

        Kick cash drawer on pin 2 (:py:const:`~escpos.constants.CD_KICK_2`)
        or pin 5 (:py:const:`~escpos.constants.CD_KICK_5`)
        according to the default parameters.
        For non default parameters send a decimal sequence i.e.
        [27,112,48] or [27,112,0,25,255].

        :param pin: pin number, 2 or 5 or list of decimals
        :raises: :py:exc:`~escpos.exceptions.CashDrawerError`
        """
        if pin == 2:
            self._raw(CD_KICK_2)
        elif pin == 5:
            self._raw(CD_KICK_5)
        else:
            try:
                self._raw(CD_KICK_DEC_SEQUENCE(*pin))
            except TypeError as err:
                raise CashDrawerError(str(err))

    def linedisplay_select(self, select_display: bool = False) -> None:
        """Select the line display or the printer.

        This method is used for line displays that are daisy-chained between your computer and printer.
        If you set `select_display` to true, only the display is selected and if you set it to false,
        only the printer is selected.

        :param select_display: whether the display should be selected or the printer
        """
        if select_display:
            self._raw(LINE_DISPLAY_OPEN)
        else:
            self._raw(LINE_DISPLAY_CLOSE)

    def linedisplay_clear(self) -> None:
        """Clear the line display and reset its settings.

        This method is used for line displays that are daisy-chained between your computer and printer.
        """
        self._raw(LINE_DISPLAY_CLEAR)

    def linedisplay(self, text: str) -> None:
        """Display text on a line display connected to your printer.

        You should connect a line display to your printer. You can do this by daisy-chaining
        the display between your computer and printer.

        :param text: Text to display
        """
        self.linedisplay_select(select_display=True)
        self.linedisplay_clear()
        self.text(text)
        self.linedisplay_select(select_display=False)

    def hw(self, hw: str) -> None:
        """Hardware operations.

        :param hw: hardware action, may be:

            * INIT
            * SELECT
            * RESET
        """
        if hw.upper() == "INIT":
            self._raw(HW_INIT)
            # ESC @ resets all settings including the active code page.
            # Force a fresh code page selection.
            self.magic.reset_encoding()
            self._font = None
        elif hw.upper() == "SELECT":
            self._raw(HW_SELECT)
        elif hw.upper() == "RESET":
            self._raw(HW_RESET)
        else:  # DEFAULT: DOES NOTHING
            pass

    def print_and_feed(self, n: int = 1) -> None:
        """Print data in print buffer and feed *n* lines.

        If n not in range (0, 255) then a ValueError will be raised.

        :param n: number of n to feed. 0 <= n <= 255. default: 1
        :raises ValueError: if not 0 <= n <= 255
        """
        if 0 <= n <= 255:
            # ESC d n
            self._raw(ESC + b"d" + n.to_bytes())
        else:
            raise ValueError("n must be betwen 0 and 255")

    def control(self, ctl: str, count: int = 5, tab_size: int = 8) -> None:
        """Feed control sequences.

        :param ctl: string for the following control sequences:

            * LF *for Line Feed*
            * FF *for Form Feed*
            * CR *for Carriage Return*
            * HT *for Horizontal Tab*
            * VT *for Vertical Tab*

        :param count: integer between 1 and 32, controls the horizontal tab count. Defaults to 5.
        :param tab_size: integer between 1 and 255, controls the horizontal tab size in characters. Defaults to 8
        :raises: :py:exc:`~escpos.exceptions.TabPosError`
        """
        # Set position
        if ctl.upper() == "LF":
            self._raw(CTL_LF)
        elif ctl.upper() == "FF":
            self._raw(CTL_FF)
        elif ctl.upper() == "CR":
            self._raw(CTL_CR)
        elif ctl.upper() == "HT":
            if not (0 <= count <= 32 and 1 <= tab_size <= 255 and count * tab_size < 256):
                raise TabPosError()
            else:
                # Set tab positions
                self._raw(CTL_SET_HT)
                for iterator in range(1, count):
                    self._raw((iterator * tab_size).to_bytes())
                self._raw(NUL)
        elif ctl.upper() == "VT":
            self._raw(CTL_VT)

    def panel_buttons(self, enable: bool = True) -> None:
        """Control the panel buttons on the printer (e.g. FEED).

        When enable is set to False the panel buttons on the printer
        will be disabled.
        Calling the method with `enable=True` or without argument
        will enable the panel buttons.

        If panel buttons are enabled, the function of the panel button,
        such as feeding, will be executed upon pressing the button.
        If the panel buttons are disabled, pressing them will not have
        any effect.

        This command is effective until the printer is initialized,
        resetted or power-cycled.
        The default is enabled panel buttons.

        Some panel buttons will always work, especially when the
        printer is opened.
        See for more information the manual of your printer and
        the escpos-command-reference.

        :param enable: controls the panel buttons
        """
        if enable:
            self._raw(PANEL_BUTTON_ON)
        else:
            self._raw(PANEL_BUTTON_OFF)

    def query_status(self, mode: bytes, raise_not_valid=False) -> bytes:
        """Query the printer for its status.

        Returns byte array containing it.

        :param mode: Integer that sets the status mode queried to the printer.
            - RT_STATUS_ONLINE: Printer status.
            - RT_STATUS_PAPER: Paper sensor.
        :param raise_not_valid: Default False.
                                False to log error but do not raise exception.
        :raises: :py:exc:`~escpos.exceptions.ValidationError`
        """
        self._raw(mode)
        status = self._read()
        is_valid = self._check_valid_response(status)
        if not is_valid:
            logging.error("Invalid status data: Couldn't get a valid printer response.")
            if raise_not_valid:
                raise ValidationError("An attemp to read a response value from the device returned an invalid response")
            return b""
        return status

    def _check_valid_response(self, resp: bytes) -> bool:
        """Check a byte to be a valid ESC/POS response.

        Check if a byte is in the format 0xx1xx10 which is the unique way to
        distinguish a possible printer's response from other bytes.

        A printer response is obtained after a Real Time Status Query command (DLE EOT).

        :param resp: A byte containing the printer's response.
        """
        if len(resp) == 0 or len(resp) > 1:
            return False
        # Check bits 7 or 0 are not 1
        is_valid_7_0 = (resp[0] & 0b10000001) == 0b00000000
        # Return True if additionally bits 4 and 1 are 1
        return is_valid_7_0 and (resp[0] & 0b00010010) == 0b00010010

    def is_online(self) -> bool:
        """Query the online status of the printer.

        :returns: When online, returns ``True``; ``False`` otherwise.
        """
        status = self.query_status(RT_STATUS_ONLINE)
        if len(status) == 0:
            logging.warning("Unknown online status data")
            return False
        return not (status[0] & RT_MASK_OFFLINE == RT_MASK_OFFLINE)

    def paper_status(self) -> int:  # could be IntEnum
        """Query the paper status of the printer.

        Returns 2 if there is plenty of paper, 1 if the paper has arrived to
        the near-end sensor and 0 if there is no paper.

        :returns: 2: Paper is adequate. 1: Paper ending. 0: No paper.
        """
        status = self.query_status(RT_STATUS_PAPER)
        if len(status) == 0:
            logging.warning("Unknown paper status data")
            return 0
        if status[0] & RT_MASK_NOPAPER == RT_MASK_NOPAPER:
            return 0
        if status[0] & RT_MASK_LOWPAPER == RT_MASK_LOWPAPER:
            return 1
        if status[0] & RT_MASK_PAPER == RT_MASK_PAPER:
            return 2
        # not reached
        return 0

    def printer_id(self, info: PrinterIdInfo = "model_id", raise_not_valid: bool = False) -> bytes:
        r"""Query the printer for its ID with the ``GS I`` command.

        The printer answers ``model_id``, ``type_id`` and ``version_id`` with a single byte.
        The other values come back as a block, and this method returns only its data:
        the ``0x5F`` header and the ``NUL`` footer are removed.
        A printer that has no value for a block, such as no serial number,
        sends an empty block, and this method returns ``b""`` without an error.

        Not every printer supports every value. Check your printer's manual.
        ``GS I`` is not a real-time command: while the printer is offline,
        for example with the cover open, it answers only after the error is cleared.
        A printer that does not answer can make the connection raise its own
        timeout error, for example on USB or network connections.

        Example::

            p.printer_id("model_name")  # b'TM-T88V'
            p.printer_id("model_id")  # b'\x20'

        :param info: The ID to query. One of:

            - ``model_id``: printer model ID (one byte)
            - ``type_id``: type ID (one byte)
            - ``version_id``: version ID (one byte)
            - ``firmware``: firmware version
            - ``manufacturer``: manufacturer name
            - ``model_name``: printer model name
            - ``serial``: serial number
            - ``fonts``: font of the language
        :param raise_not_valid: Default False.
                                False to log an error and return ``b""`` on an invalid response.
                                True to tell an invalid response from an empty block.
        :returns: the ID data as bytes, or ``b""`` if the response is not valid.
        :raises: :py:exc:`ValueError` for an unknown ``info``,
            :py:exc:`NotImplementedError` if the connection cannot read from the printer,
            :py:exc:`~escpos.exceptions.ValidationError` for an invalid response
            when ``raise_not_valid`` is set
        """
        try:
            n = PRINTER_ID_INFO[info]
        except KeyError:
            raise ValueError(f"Unknown printer ID info '{info}'. Use one of: {', '.join(PRINTER_ID_INFO)}") from None
        if not self._printer_id_supported:
            raise NotImplementedError(f"{type(self).__name__} cannot read the printer ID")

        self._raw(PRINTER_ID + bytes((n,)))

        if info in PRINTER_ID_SINGLE_BYTE_INFO:
            resp = bytes(self._read())
            if len(resp) == 1:
                return resp
        else:
            resp = self._read_printer_id_block()
            if (
                len(resp) <= PRINTER_ID_BLOCK_MAX_SIZE
                and resp.startswith(PRINTER_ID_BLOCK_HEADER)
                and resp.endswith(PRINTER_ID_BLOCK_FOOTER)
            ):
                return resp[len(PRINTER_ID_BLOCK_HEADER) : -len(PRINTER_ID_BLOCK_FOOTER)]

        logging.error("Invalid printer ID data for '%s': %r", info, resp)
        if raise_not_valid:
            raise ValidationError(f"An attempt to read the printer ID '{info}' returned an invalid response: {resp!r}")
        return b""

    def _read_printer_id_block(self) -> bytes:
        """Read a ``GS I`` block response up to its ``NUL`` footer.

        A block can be longer than one read returns, so read until the footer,
        an empty read, or the largest possible block.
        """
        resp = b""
        while len(resp) < PRINTER_ID_BLOCK_MAX_SIZE:
            chunk = self._read()
            if not chunk:
                break
            resp += bytes(chunk)
            if PRINTER_ID_BLOCK_FOOTER in resp:
                return resp[: resp.index(PRINTER_ID_BLOCK_FOOTER) + 1]
        return resp

    def target(self, type: str = "ROLL") -> None:
        """Select where to print to.

        Print to the thermal printer by default (ROLL) or
        print to the slip dot matrix printer if supported (SLIP)
        """
        if type.upper() == "ROLL":
            self._raw(SHEET_ROLL_MODE)
        elif type.upper() == "SLIP":
            self._raw(SHEET_SLIP_MODE)
        else:
            raise ValueError("Unsupported target")

    def eject_slip(self) -> None:
        """Eject the slip/cheque."""
        self._raw(SLIP_EJECT)

    def print_and_eject_slip(self) -> None:
        """Print and eject.

        Prints data from the buffer to the slip station and if the paper
        sensor is covered, reverses the slip out the front of the printer
        far enough to be accessible to the operator.
        The impact station opens the platen in all cases.
        """
        self._raw(SLIP_PRINT_AND_EJECT)

    def use_slip_only(self) -> None:
        """Select the Slip Station for all functions.

        The receipt station is the default setting after the printer
        is initialized or the Clear Printer (0x10) command is received
        """
        self._raw(SLIP_SELECT)

    def buzzer(self, times: int = 2, duration: int = 4) -> None:
        """Activate the internal printer buzzer on supported printers.

        The 'times' parameter refers to the 'n' escpos command parameter,
        which means how many times the buzzer will be 'beeped'.

        :param times: Integer between 1 and 9, indicates the buzzer beeps.
        :param duration: Integer between 1 and 9, indicates the beep duration.
        :returns: None
        """
        if not 1 <= times <= 9:
            raise ValueError("times must be between 1 and 9")
        if not 1 <= duration <= 9:
            raise ValueError("duration must be between 1 and 9")

        self._raw(BUZZER + times.to_bytes() + duration.to_bytes())

    def set_print_speed(self, speed: int) -> None:
        """Set the print speed of the printer.

        Please note that accepted speed values vary between printer models.

        :param speed: Integer between 1 and 17, indicates the print speed.
        :returns: None
        """
        if not 1 <= speed <= 17:
            raise ValueError("speed must be between 1 and 17")

        self._raw(SET_PRINT_SPEED + speed.to_bytes(1, "big"))

    def _check_persistent_print_quality_support(self) -> None:
        """Require a transport that can read user setting replies."""
        if type(self)._read is Escpos._read:
            raise NotImplementedError("Persistent print quality requires a bidirectional transport")

    def _read_user_setting_response(self, header: bytes) -> bytes:
        """Read a complete NUL-terminated user setting reply, including fragmented replies."""
        response = bytearray()
        deadline = time.monotonic() + 5
        for _ in range(64):
            if len(response) >= 64 or time.monotonic() >= deadline:
                break
            chunk = self._read()
            # USB can deliver an empty packet between complete reply frames.
            response.extend(chunk)
            start = response.find(header)
            if start >= 0:
                end = response.find(NUL, start + len(header))
                if end >= 0:
                    return bytes(response[start + len(header) : end])
        raise ValidationError("A complete user setting response was not received")

    def _query_customized_setting(self, number: int) -> int:
        """Query one customized setting with GS ( E Function 6."""
        self._raw(GS + b"(E\x02\x00\x06" + bytes([number]))
        response = self._read_user_setting_response(b"\x37\x27" + str(number).encode("ascii") + b"\x1f")
        if not 1 <= len(response) <= 5 or not response.isdigit():
            raise ValidationError("Invalid customized setting value")
        value = int(response)
        if value > 65535:
            raise ValidationError("Customized setting value is out of range")
        return value

    def get_persistent_print_quality(self) -> dict[str, int]:
        """Read saved print density and speed with Epson GS ( E Function 6.

        This queries NV settings without changing them or resetting the printer.
        The saved speed can differ from a temporary override set by
        :meth:`set_print_speed`. Reading requires a bidirectional transport;
        blocking reads are subject to that transport's timeout.
        USB reads use PyUSB's default timeout; ``Usb(timeout=...)`` controls writes.

        Values are returned as the printer's unsigned 16-bit customized values
        for parameters 5 (density) and 6 (speed). Their meaning and supported
        ranges depend on the model; consult its command reference.

        :return: Dictionary with the raw ``density`` and ``speed`` setting values.
        :raises NotImplementedError: If the transport cannot return raw setting replies.
        :raises ValidationError: If a response is incomplete or contains an invalid value.
        """
        self._check_persistent_print_quality_support()
        density = self._query_customized_setting(5)
        speed = self._query_customized_setting(6)
        return {"density": density, "speed": speed}

    def set_persistent_print_quality(self, *, density: int | None = None, speed: int | None = None) -> None:
        """Save print density and speed with Epson GS ( E Function 5.

        This enters user setting mode, writes only the supplied settings, reads
        them back to verify, then leaves setting mode and resets the printer. Call
        only while printing is stopped and the receive/print buffers are empty.
        Do not call for every receipt: the values survive power cycles.

        This resets text formatting and code page state. If communication fails,
        settings may already have changed; do not automatically retry. Blocking
        reads are subject to the underlying transport's timeout.
        USB reads use PyUSB's default timeout; ``Usb(timeout=...)`` controls writes.

        Only use this on printers that document customized values 5 and 6.
        The accepted ranges and meanings are model-dependent. Values use the
        unsigned 16-bit representation in the model's command reference.
        The connection may need to be reopened after the software reset.
        CUPS, LP, File and Dummy cannot provide the required raw replies.

        For example, TM-T88V density 6 means 130% and speed 1 is the slowest.
        This differs from the legacy ``set(density=...)`` command.

        :param density: Customized value for parameter 5, an integer from 0 to 65535.
        :param speed: Customized value for parameter 6, an integer from 0 to 65535.
            Omitted parameters remain unchanged; supply at least one parameter.
        :raises ValueError: If a level is invalid or no setting is supplied.
        :raises NotImplementedError: If the transport cannot return raw setting replies.
        :raises ValidationError: If entering setting mode or verifying the saved values fails.
        """
        values = {}
        for name, level in (("density", density), ("speed", speed)):
            if level is not None and (type(level) is not int or not 0 <= level <= 65535):
                raise ValueError(f"{name} must be an unsigned 16-bit integer")
        if density is not None:
            values[5] = density
        if speed is not None:
            values[6] = speed
        if not values:
            raise ValueError("Supply density or speed")
        self._check_persistent_print_quality_support()
        exit_command = GS + b"(E\x04\x00\x02OUT"
        self.hw("INIT")
        try:
            self._raw(GS + b"(E\x03\x00\x01IN")
            if self._read_user_setting_response(b"\x37\x20"):
                raise ValidationError("Unexpected user setting mode response")
            payload = b"\x05" + b"".join(
                bytes([number]) + value.to_bytes(2, "little") for number, value in values.items()
            )
            self._raw(GS + b"(E" + len(payload).to_bytes(2, "little") + payload)
            for number, expected in values.items():
                if self._query_customized_setting(number) != expected:
                    raise ValidationError("Customized setting readback did not match")
        except BaseException:
            try:
                self._raw(exit_command)
            except Exception:
                # Keep the original error visible, e.g. when the connection dropped.
                logger.exception("Could not leave user setting mode")
            raise
        self._raw(exit_command)

    def _enter_kanji_mode(self) -> None:
        """Enter Kanji mode."""
        self._raw(KANJI_ENTER_KANJI_MODE)

    def _exit_kanji_mode(self) -> None:
        """Exit Kanji mode."""
        self._raw(KANJI_EXIT_KANJI_MODE)

    def kanji_text(self, text: str) -> None:
        """Print Kanji text.

        :param text: The Kanji text.
        :param encoding: The encoding of the text.
        :raises ValueError: If the Kanji encoding is not set.
        """
        if self.kanji_encoding is None:
            raise ValueError("Kanji encoding not set")
        elif self.kanji_encoding == "iso2022_jp":
            # ISO-2022-JP encoding is a stateful encoding.
            # We need to enter and exit Kanji mode.
            self._iso2022jp_text(text)
        else:
            encoded_text = text.encode(self.kanji_encoding, "ignore")
            self._enter_kanji_mode()
            self._raw(encoded_text)
            self._exit_kanji_mode()

    def _iso2022jp_text(self, text: str) -> None:
        """Print ISO-2022-JP text."""
        encoded = text.encode("iso2022_jp", "ignore")
        while len(encoded) > 0:
            # find the next escape sequence
            escape_pos = encoded.find(b"\x1b", 1)
            if escape_pos == -1:
                current_chunk = encoded
                encoded = b""
            else:
                current_chunk = encoded[:escape_pos]
                encoded = encoded[escape_pos:]

            # find encoding
            if not current_chunk.startswith(ESC):
                # ASCII
                self._raw(current_chunk)
            elif current_chunk.startswith(ISO2022_JP_ASCII):
                # ASCII
                stripped = current_chunk[len(ISO2022_JP_ASCII) :]
                self._raw(stripped)
            elif current_chunk.startswith(ISO2022_JP_JIS_X_0208_1983):
                # JIS X 0208-1983
                stripped = current_chunk[len(ISO2022_JP_JIS_X_0208_1983) :]
                self._enter_kanji_mode()
                self._raw(stripped)
                self._exit_kanji_mode()
            else:
                # unknown encoding
                pretty_sequence = " ".join([hex(b) for b in current_chunk])
                raise ValueError("Unimplemented ISO-2022-JP escape sequence: " + pretty_sequence)

    def set_kanji_decoration(
        self,
        *,
        double_width: bool = False,
        double_height: bool = False,
        underline: Literal[0, 1, 2] = 0,
    ) -> None:
        """Set the Kanji print mode.

        :param double_width: Doubles the width of the text.
        :param double_height: Doubles the height of the text.
        :param underline: Underlines the text.
        """
        n: int = 0x00
        if double_width:
            n |= 0x04
        if double_height:
            n |= 0x08
        self._raw(KANJI_PRINT_MODE + n.to_bytes())
        self.set_kanji_underline(underline)

    def set_kanji_underline(
        self,
        underline: Literal[0, 1, 2] = 0,
    ) -> None:
        """Set the Kanji underline mode.

        Some printers may only support 1 dot width underline.

        :param underline:
            The underline mode.
            0 = Unset underline.
            1 = Set underline with 1 dot width.
            2 = Set underline with 2 dot width.
        """
        self._raw(KANJI_UNDERLINE + underline.to_bytes())

    def define_user_defined_kanji(
        self,
        code: bytes,
        data: bytes,
    ) -> None:
        """Set a user defined Kanji character.

        :param code: The Kanji code.
        :param data: The Kanji data.
        """
        self._raw(KANJI_DEFINE_USER_DEFINED + code + data)

    def delete_user_defined_kanji(
        self,
        code: bytes,
    ) -> None:
        """Delete a user defined Kanji character.

        :param code: The Kanji code.
        """
        self._raw(KANJI_DELETE_USER_DEFINED + code)

    def write_user_defined_kanji(
        self,
        code: bytes,
    ) -> None:
        """Write a user defined Kanji character.

        :param code: The Kanji code.
        """
        self._enter_kanji_mode()
        self._raw(code)
        self._exit_kanji_mode()

    def set_kanji_encoding(
        self,
        encoding: Literal[
            "iso2022_jp",
            "shift_jis",
            "shift_jis_2004",
            "euc_kr",  # FIXME test with real device,
            "big5",  # FIXME test with real device,
            "gb2312",  # FIXME test with real device,
            "gb18030",  # FIXME test with real device,
        ],
    ) -> None:
        """Select the Kanji encoding.

        This command is available only for Japanese model printers.

        :param code: Encoding.
        :raises ValueError: If the encoding is invalid.

        .. todo:: Test the encodings marked above with `FIXME` with a real device.
        """
        # Japanese model printer have several Kanji encoding modes.
        if (
            encoding == "iso2022_jp"
            or encoding == "euc_kr"
            or encoding == "big5"
            or encoding == "gb2312"
            or encoding == "gb18030"
        ):
            self._raw(KANJI_SET_ENCODING + b"\x00")
            self.kanji_encoding = encoding
        elif encoding == "shift_jis":
            self._raw(KANJI_SET_ENCODING + b"\x01")
            self.kanji_encoding = encoding
        elif encoding == "shift_jis_2004":
            self._raw(KANJI_SET_ENCODING + b"\x02")
            self.kanji_encoding = encoding
        else:
            raise ValueError("Invalid encoding")

    def set_kanji_spacing(
        self,
        left_spacing: int,
        right_spacing: int,
    ) -> None:
        """Set the Kanji spacing.

        Spacing is either 0-255 or 0-32 according to the printer model.

        :param left_spacing: The left spacing.
        :param right_spacing: The right spacing.
        """
        self._raw(KANJI_SET_SPACING + left_spacing.to_bytes() + right_spacing.to_bytes())

    def set_kanji_quadruple_size(
        self,
        enable: bool,
    ) -> None:
        """Set the Kanji quadruple size.

        :param enable: Enable quadruple size.
        """
        self._raw(KANJI_SET_QUADRUPLE_SIZE + int(enable).to_bytes())

    def set_kanji_font(
        self,
        font: Literal[0, 1, 2],
    ) -> None:
        """Set the Kanji font.

        :param font: The Kanji font.
            0 font A
            1 font B
            2 font C
            Some fonts may not be available on all printers.
        """
        self._raw(KANJI_SET_CHAR_STYLE + b"\x02\x00\x30" + font.to_bytes())


class EscposIO:
    r"""ESC/POS Printer IO object.

    Allows the class to be used together with the `with`-statement. You have to define a printer instance
    and assign it to the EscposIO class.
    This example explains the usage:

    .. code-block:: Python

        with EscposIO(printer.Serial('/dev/ttyUSB0')) as p:
            p.set(font='a', custom_size=True, width=1, height=2, align='center', bold=True)
            p.printer.set(align='left')
            p.printer.image('logo.gif')
            p.writelines('Big line\\n', font='b')
            p.writelines('Привет')
            p.writelines('BIG TEXT', width=2)

    After the `with`-statement the printer automatically cuts the paper if `autocut` is `True`.
    """

    def __init__(self, printer: Escpos, autocut: bool = True, autoclose: bool = True, **kwargs) -> None:
        """Initialize object.

        :param printer: An EscPos-printer object
        :param autocut: If True, paper is automatically cut after the `with`-statement *default*: True
        :param kwargs: These arguments will be passed to :py:meth:`escpos.Escpos.set()`
        """
        self.printer = printer
        self.params = kwargs
        self.autocut = autocut
        self.autoclose = autoclose

    def set(self, **kwargs) -> None:
        """Set the printer-parameters.

        Controls which parameters will be passed to :py:meth:`Escpos.set() <escpos.escpos.Escpos.set()>`.
        For more information on the parameters see the :py:meth:`set() <escpos.escpos.Escpos.set()>`-methods
        documentation. These parameters can also be passed with this class' constructor or the
        :py:meth:`~escpos.escpos.EscposIO.writelines()`-method.

        :param kwargs: keyword-parameters that will be passed to :py:meth:`Escpos.set() <escpos.escpos.Escpos.set()>`
        """
        self.params.update(kwargs)

    def writelines(self, text: str, **kwargs) -> None:
        """Print text."""
        params = dict(self.params)
        params.update(kwargs)

        if isinstance(text, str):
            lines = text.split("\n")
        elif isinstance(text, list) or isinstance(text, tuple):
            lines = text
        else:
            lines = [
                f"{text}",
            ]

        # TODO check Unicode handling
        # TODO flush? or on print? (this should prob rather be handled by the _raw-method)
        for line in lines:
            self.printer.set(**params)
            self.printer.text(f"{line}\n")

    def close(self) -> None:
        """Close printer.

        Called upon closing the `with`-statement.
        """
        self.printer.close()

    def __enter__(self, **kwargs: Any) -> EscposIO:
        """Enter context."""
        return self

    def __exit__(
        self,
        type: type[BaseException] | None,
        value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Cut and close if configured.

        If :py:attr:`autocut <escpos.escpos.EscposIO.autocut>` is `True` (set by this class' constructor),
        then :py:meth:`printer.cut() <escpos.escpos.Escpos.cut()>` will be called here.
        """
        if not (type is not None and issubclass(type, Exception)):
            if self.autocut:
                self.printer.cut()

        if self.autoclose:
            self.close()
