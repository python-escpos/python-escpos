Usage
=====

:Last Reviewed: 2026-12-27

Define your printer
-------------------

USB printer
^^^^^^^^^^^

Before creating your Python ESC/POS printer instance, consult the system to obtain
the printer parameters. This is done with the 'lsusb' command.

Run the command and look for the "Vendor ID" and "Product ID" and write
down the values. These values are displayed just before the name
of the device with the following format:

::

    xxxx:xxxx

Example:

::

    # lsusb
    Bus 002 Device 001: ID 04b8:0202 Epson ...

Write down the values in question, then issue the following command
so you can get the addresses of the "End Points"

::

    # lsusb -vvv -d xxxx:xxxx | grep bEndpointAddress
          bEndpointAddress     0x82  EP 2 IN
          bEndpointAddress     0x01  EP 1 OUT

The line ending with ``IN`` yields the "Input Endpoint" address and the line
ending with ``OUT`` yields the "Output Endpoint" address.

**USB Printer initialization**

::

    p = printer.Usb(0x04b8,0x0202)

By default the "Input Endpoint" address is "0x82" and the "Output Endpoint"
address is "0x01". If you have other values then you can define them on
your instance. The "Interface" number is always "0" and cannot be changed. So, assuming that we have another printer, CT-S2000,
manufactured by Citizen (with "Vendor ID" of 2730 and "Product ID" of 0fff)
where in\_ep is on 0x81 and out\_ep=0x02, then the printer definition should
look like:

**Generic USB Printer initialization**

::

    p = printer.Usb(0x2730, 0x0fff, in_ep=0x81, out_ep=0x02)

**Several printers of the same model**

When two printers share the same "Vendor ID" and "Product ID", pick one by its
USB serial number. Anything in ``usb_args`` is passed on to ``usb.core.find()``
of `PyUSB <https://github.com/pyusb/pyusb>`_, which compares it with the device's
attributes:

::

    p1 = printer.Usb(0x04b8, 0x0202, usb_args={"serial_number": "4E334A0012345"})
    p2 = printer.Usb(0x04b8, 0x0202, usb_args={"serial_number": "4E334A0067890"})

To list the serial numbers of the connected printers:

::

    import usb.core

    for dev in usb.core.find(find_all=True, idVendor=0x04b8, idProduct=0x0202):
        print(dev.serial_number)

``lsusb -v -d 04b8:0202 | grep iSerial`` shows them too.

Not every printer reports a serial number. For any other rule, pass a function
as ``custom_match``: it gets each device and returns ``True`` for the one to use.
For example, to pick the printer plugged into a given USB port:

::

    p = printer.Usb(
        0x04b8,
        0x0202,
        usb_args={"custom_match": lambda dev: dev.bus == 1 and dev.port_numbers == (1, 5)},
    )

The port path stays the same as long as the printer stays in the same port.

Network printer
^^^^^^^^^^^^^^^

You only need the IP of your printer, either because it is getting its
IP by DHCP or you set it manually.

**Network Printer initialization**

::

    p = printer.Network("192.168.1.99")

Serial printer
^^^^^^^^^^^^^^

Most of the default values set by the DIP switches for the serial
printers, have been set as default on the serial printer class, so the
only thing you need to know is which serial port the printer is connected
to.

**Serial printer initialization**

::

    p = printer.Serial("/dev/ttyUSB0")

    # on a Windows OS serial devices are typically accessible as COM
    p = printer.Serial("COM1")

Other printers
^^^^^^^^^^^^^^

Some printers under `/dev` can't be used or initialized with any of the
methods described above. Usually, those are printers used by printcap,
however, if you know the device name, you could try to initialize by
passing the device node name.

::

    p = printer.File("/dev/usb/lp1")

There is no default, so you always need to pass the device node name.

Define your instance
--------------------

The following example demonstrates how to initialize the Epson TM-T88IV
on a USB interface.

::

    from escpos import *
    """ Seiko Epson Corp. Receipt Printer M129 Definitions (EPSON TM-T88IV) """
    p = printer.Usb(0x04b8,0x0202, profile="TM-T88IV")
    # Print text
    p.text("Hello World\n")
    # Print image
    p.image("logo.gif")
    # Print QR Code
    p.qr("You can readme from your smartphone")
    # Print barcode
    p.barcode('4006381333931','EAN13',64,2,'','')
    # Cut paper
    p.cut()

Standard python constraints on libraries apply. This means especially
that you should not name the script in which you implement these lines
should not be named ``escpos`` as this would collide with the name of
the library.

Configuration File
------------------

You can create a configuration file for python-escpos. This will
allow you to use the CLI, and skip some setup when using the library
programmatically.

The default configuration file is named ``config.yaml`` and uses the YAML
format. For Windows it is probably at::

    %LOCALAPPDATA%/python-escpos/python-escpos/config.yaml

For macOS::

    $HOME/Library/Application Support/python-escpos/config.yaml

And for Linux::

    $HOME/.config/python-escpos/config.yaml

If you are not sure, run::

    from escpos import config
    c = config.Config()
    c.load()

If it can't find the configuration file in the default location, it will tell
you where it's looking. You can always pass the path of a configuration file,
or of the directory containing ``config.yaml``, to the ``load()`` method.

To load the configured printer, run::

    from escpos import config
    c = config.Config()
    printer = c.printer()


The printer section
^^^^^^^^^^^^^^^^^^^

The ``printer`` configuration section defines a default printer to create.

The only required parameter is ``type``. The value of this has to be one of the
printers defined in :doc:`/user/printers`.

The rest of the given parameters will be passed on to the initialization of the printer class.
Use these to overwrite the default values as specified in :doc:`/user/printers`.
This implies that the parameters have to match the parameter-names of the respective printer class.

An example file printer::

    printer:
            type: File
            devfile: /dev/someprinter
            profile: TM-U220

And for a network printer::

    printer:
            type: Network
            host: 127.0.0.1
            port: 9000
            profile: TM-U220

An USB-printer could be defined by::

    printer:
            type: Usb
            idVendor: 0x1234
            idProduct: 0x5678
            in_ep: 0x82
            out_ep: 0x01
            profile: TM-U220

Printing text right
-------------------

Python-escpos is designed to accept Unicode.

For normal usage you can simply pass your text to the printers ``text()``-function. It will automatically guess
the right code page and then send the encoded data to the printer. If this feature does not work, please try to
isolate the error and then create an issue on the GitHub project page.

If you want or need to you can manually set the code page.
For this please use the ``charcode()``-function.
You can set any code page that is listed for your printer in :ref:`available-profiles`.
If the code page is not part of the profile, a ``KeyError`` will be raised.
After you have manually set the code page the printer won't change it anymore.
You can revert to normal behavior by setting charcode to ``AUTO``.

Arabic, Persian and Urdu text
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Arabic script is written from right to left, and most letters change their shape
to join the letters next to them.
``text()`` sends one code page character per letter, in the order they are stored.
Unless your printer joins and reorders the letters itself, a word like ``عصير`` is
printed with its letters apart and in reverse order
(see `issue #633 <https://github.com/python-escpos/python-escpos/issues/633>`_).

Printing the text as an image works on any printer that can print images.
For example, `khatt <https://github.com/DrEssam97/khatt>`_ (``pip install "khatt>=0.10"``)
draws Arabic text with its letters joined and in the right order, without any
system libraries.
Its ``receipt_image()`` lays out a whole receipt at the printer's width:

.. code-block:: Python

   import khatt
   from escpos.printer import Usb

   p = Usb(0x04b8, 0x0202, profile="TM-T88V")

   receipt = khatt.receipt_image(
       [
           ("عصير برتقال", "٢٥ ج.م"),
           ("كعكة", "١٥ ج.م"),
           "---",
           ("المجموع", "٤٠ ج.م"),
       ],
       width=512,  # the printer's width in dots (512 for the TM-T88V)
       title="مقهى الخط",
       footer="شكرًا لزيارتكم",
   )
   p.image(receipt)
   p.cut()

Each row is a line of text or an ``(item, price)`` pair, and ``"---"`` draws a
divider. ``width`` must not be wider than the printer prints, which is
``media.width.pixels`` in its profile.
For other layouts, ``khatt.caption_image()`` draws any text as an image.

Resolving bus timeout issues during printing images
---------------------------------------------------

If an error message such as "USBTimeoutError: [Errno 110] Operation timed out" occurs,
setting a sleep time between printing fragments can help.

This can be done with the :meth:`.set_sleep_in_fragment()` method.

Advanced Usage: Print from binary blob
--------------------------------------

Imagine you have a file with ESC/POS-commands in binary form. This could be useful for testing capabilities of your
printer with a known working combination of commands.
You can print this data with the following code, using the standard methods of python-escpos. (This is an
advantage of the fact that `_raw()` accepts binary strings.)

::

    from escpos import printer
    p = printer.Serial()  # adapt this to your printer model

    file = open("binary-blob.bin", "rb")  # read in the file containing your commands in binary-mode
    data = file.read()
    file.close()

    p._raw(data)

That's all, the printer should then print your data. You can also use this technique to let others reproduce an issue
that you have found. (Just "print" your commands to a File-printer on your local file system.)
However, please keep in mind, that often it is easier and better to just supply the code that you are using.

Here you can download an example, that will print a set of common barcodes:

    * :download:`barcode.bin </download/barcode.bin>` by `@mike42 <https://github.com/mike42>`_

.. _advanced-usage-change-capabilities-profile:

Advanced Usage: change where is the capabilities-profile
--------------------------------------------------------

Packaged together with the escpos-code is a capabilities-file. This file in
JSON-format describes the capabilities of different printers. It is developed and hosted in
`escpos-printer-db <https://github.com/receipt-print-hq/escpos-printer-db>`_.

Certain applications like the usage of `cx_freeze <https://cx-freeze.readthedocs.io>`_ might change the
packaging structure. This leads to the capabilities-profile not being found.
In this case you can use the environment-variable `ESCPOS_CAPABILITIES_FILE`.
The following code is an example.

.. code-block:: shell

   # use packaged capabilities-profile
   python-escpos cut

   # use capabilities-profile that you have put in /usr/python-escpos
   export ESCPOS_CAPABILITIES_FILE=/usr/python-escpos/capabilities.json
   python-escpos cut

   # use packaged file again
   unset ESCPOS_CAPABILITIES_FILE
   python-escpos cut


Hint: preprocess printing
-------------------------

Printing images directly to the printer is rather slow.
One factor that slows down the process is the transmission over e.g. serial port.

Apart from configuring your printer to use the maximum baudrate (in the case of serial-printers), there is not much
that you can do.
However you could use the :py:class:`escpos.printer.Dummy`-printer to preprocess your image.
This is probably best explained by an example:

.. code-block:: Python

   from escpos.printer import Serial, Dummy

   p = Serial()
   d = Dummy()

   # create ESC/POS for the print job, this should go really fast
   d.text("This is my image:\n")
   d.image("funny_cat.png")
   d.cut()

   # send code to printer
   p._raw(d.output)

This way you could also store the code in a file and print it later.
You could then for example print the code from another process than your main-program and thus reduce the waiting time.
(Of course this will not make the printer print faster.)

Troubleshooting
---------------

This section gathers various hints on troubleshooting.

Print with STAR TSP100 family
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
Printer of the STAR TSP100 family do not have a native ESC/POS mode, which
is why you will not be able to directly print with this library to the printer.

However, for Windows it is possible to use the
`Win32Raw <https://python-escpos.readthedocs.io/en/latest/user/printers.html#win32raw>`_
printer type instead by supplying the printer name.
Only after enabling ESC/POS emulation found in the online documentation of
`Star Micronics <https://www.starmicronics.com/help-center/knowledge-base/configure-tsp100-series-printers-esc-pos-mode/>`_.

.. code-block:: Python

    p = Win32Raw(<printer-name>)

Currently it does not seem to be possible to emulate ESC/POS on Linux.

More information on this topic can be found in the
`discussion in the python-escpos project <https://github.com/python-escpos/python-escpos/issues/410>`_.


