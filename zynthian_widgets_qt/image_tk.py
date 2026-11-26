"""PIL.ImageTk for the shim: PhotoImage(pil_image) as a tkinter stand-in PhotoImage (RGBA pixels)"""

from zynthian_widgets_qt import tk as _tk


class PhotoImage(_tk.PhotoImage):
    def __init__(self, image=None, size=None, **kw):
        if image is not None and hasattr(image, "convert"):
            rgba = image.convert("RGBA")
            super().__init__(width=rgba.width, height=rgba.height)
            self._pixels = bytearray(rgba.tobytes())
            self._pixels_version += 1
        else:
            if size:
                kw.setdefault("width", size[0])
                kw.setdefault("height", size[1])
            super().__init__(**kw)

    def paste(self, image, box=None):
        rgba = image.convert("RGBA")
        if (rgba.width, rgba.height) == (self._w, self._h):
            self._pixels = bytearray(rgba.tobytes())
            self._changed()


BitmapImage = PhotoImage
