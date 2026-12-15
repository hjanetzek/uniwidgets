"""zyngui.zynthian_widget_base for the shim: the same API as zynthian-ui's (a Frame on the control
screen's main_frame, width / height from <Configure>, update -> get_monitors -> refresh_gui), on
the tkinter stand-in. Widget modules get it as zyngui.zynthian_widget_base (the loader)."""

from uniwidgets.shim import tk as tkinter


class zynthian_widget_base(tkinter.Frame):

    # False: no controller column while shown (zynthian-ui's SIDEBAR)
    SIDEBAR = True

    def __init__(self, parent):
        from uniwidgets.shim import loader
        super().__init__(parent.main_frame, bg=loader.gui_config().color_bg)
        self.zyngui = parent.zyngui
        self.zyngui_control = parent
        self.width = 1
        self.height = 1
        self.wide = self.zyngui_control.wide
        self.rows = self.zyngui_control.layout['rows']
        self.shown = False

        self.processor = None
        self.widget_canvas = None
        self.monitors = None
        self.bind('<Configure>', self.on_size)

    def on_size(self, event):
        """Handle GUI layout change. Returns True if the size changed"""
        if event.width == self.width and event.height == self.height:
            return False
        self.width = event.width
        self.height = event.height
        try:
            self.widget_canvas.configure(width=self.width, height=self.height)
        except Exception:
            pass
        return True

    def show(self):
        if not self.shown:
            self.shown = True

    def hide(self):
        if self.shown:
            self.shown = False

    def update(self):
        if self.shown and self.zyngui_control.shown:
            self.get_monitors()
            self.refresh_gui()

    def set_processor(self, processor):
        self.processor = processor

    def get_monitors(self):
        self.monitors = self.processor.engine.get_monitors_dict()

    def refresh_gui(self):
        pass

    def hide_on_select_mode(self):
        return True
