# Third-party notices

## yunzii-b75-lcd

Yunzii Keyboard Studio's LCD protocol constants, frame encoding, and transfer
sequences are adapted from the independently reverse-engineered
[yunzii-b75-lcd](https://github.com/syauqi/yunzii-b75-lcd) project by syauqi
(reference revision `cef4149`). The upstream protocol documentation and
reference implementation were used to add picture, GIF, clock, and page
support to this app.

The upstream project is distributed under the MIT License:

```text
MIT License

Copyright (c) 2026 syauqi

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## yunzii-b75-tui

The vendor-verified Clear stored GIF command sequence and the upload timing
notes used while checking the fastest safe transfer path are adapted from the
independently developed
[yunzii-b75-tui](https://github.com/hamen/yunzii-b75-tui) project by Ivan
Morgillo (reference revision `183301c`). The upstream project is distributed
under the MIT License:

```text
MIT License

Copyright (c) 2026 Ivan Morgillo

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

The app is built with third-party Python packages including `hidapi`,
`Pillow`, `pystray`, `pycaw`, `comtypes`, `psutil`, and `PyInstaller`. Those
packages remain under their respective licenses.
