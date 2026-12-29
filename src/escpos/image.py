"""Image format handling class.

This module contains the image format handler :py:class:`EscposImage`.

:author: `Michael Billington <michael.billington@gmail.com>`_
:organization: `python-escpos <https://github.com/python-escpos>`_
:copyright: Copyright (c) 2016 Michael Billington <michael.billington@gmail.com>
:license: MIT
"""

import math
from collections.abc import Iterator

from PIL import Image, ImageOps


class EscposImage:
    """
    Load images in, and output ESC/POS formats.

    The class is designed to efficiently delegate image processing to
    PIL, rather than spend CPU cycles looping over pixels.
    """

    def __init__(self, img_source: Image.Image | str) -> None:
        """Load in an image.

        :param img_source: PIL.Image, or filename to load one from.
        """
        if isinstance(img_source, Image.Image):
            img_original = img_source
        else:
            img_original = Image.open(img_source)

        # store image for eventual further processing (splitting)
        self.img_original = img_original

        # Convert to white RGB background, paste over white background
        # to strip alpha.
        img_original = img_original.convert("RGBA")
        im = Image.new("RGB", img_original.size, (255, 255, 255))
        im.paste(img_original, mask=img_original.split()[3])
        # Convert down to greyscale
        im = im.convert("L")
        # Invert: Only works on 'L' images
        im = ImageOps.invert(im)
        # Pure black and white
        self._im = im.convert("1")

    @property
    def width(self) -> int:
        """Return width of image in pixels."""
        width_pixels, _ = self._im.size
        return width_pixels

    @property
    def width_bytes(self) -> int:
        """Return width of image if you use 8 pixels per byte and 0-pad at the end."""
        return (self.width + 7) >> 3

    @property
    def height(self) -> int:
        """Height of image in pixels."""
        _, height_pixels = self._im.size
        return height_pixels

    def to_column_format(self, high_density_vertical: bool = True) -> Iterator[bytes]:
        """Extract slices of an image as equal-sized blobs of column-format data.

        :param high_density_vertical: Printed line height in dots
        """
        im = self._im.transpose(Image.ROTATE_270).transpose(Image.FLIP_LEFT_RIGHT)
        line_height = 24 if high_density_vertical else 8
        width_pixels, height_pixels = im.size

        for left in range(0, width_pixels, line_height):
            box = (left, 0, left + line_height, height_pixels)
            im_slice = im.transform((line_height, height_pixels), Image.EXTENT, box)
            yield im_slice.tobytes()

    def to_raster_format(self) -> bytes:
        """Convert image to raster-format binary."""
        return self._im.tobytes()

    def dithered(self) -> Image.Image:
        """Return the dithered image as black on white, so it can be loaded again unchanged.

        :return: PIL image in mode `L` that only holds black and white pixels
        """
        return ImageOps.invert(self._im.convert("L"))

    def split(self, fragment_height: int):
        """Split an image into multiple fragments after fragment_height pixels.

        :param fragment_height: height of fragment in pixels
        :raises ValueError: if fragment_height is less than one pixel
        :return: list of PIL objects
        """
        if fragment_height < 1:
            raise ValueError("fragment_height must be at least 1")
        passes = int(math.ceil(self.height / fragment_height))
        fragments = []
        for n in range(0, passes):
            left = 0
            right = self.width
            upper = n * fragment_height
            lower = min((n + 1) * fragment_height, self.height)
            box = (left, upper, right, lower)
            fragments.append(self.img_original.crop(box))
        return fragments

    def center(self, max_width: int) -> None:
        """Center image in place.

        :param: Maximum width in order to deduce x offset for centering
        :return: None
        """
        old_width, height = self._im.size
        new_size = (max_width, height)

        new_im = Image.new("1", new_size)
        paste_x = int((max_width - old_width) / 2)

        new_im.paste(self._im, (paste_x, 0))

        self._im = new_im
