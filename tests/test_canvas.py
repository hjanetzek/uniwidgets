"""Tk semantics of the recording Canvas and the tkinter stand-in (headless, no Qt)"""

import pytest

import fakes
from zynthian_widgets_qt import colors, fonts, loader, scheduler
from zynthian_widgets_qt import tk


@pytest.fixture(autouse=True)
def setup():
    loader.set_gui_config(fakes.gui_config())
    scheduler.set_scheduler(scheduler.ManualScheduler())
    fonts.set_backend(fonts.ApproxMetrics())


@pytest.fixture
def canvas():
    root = tk.Frame(None)
    root._tks_mapped = True
    root._tks_set_geometry(0, 0, 400, 300)
    c = tk.Canvas(root, highlightthickness=0)
    c.grid(sticky="news")
    return c


def test_ids_count_from_one_and_are_never_reused(canvas):
    a = canvas.create_line(0, 0, 10, 10)
    b = canvas.create_rectangle(0, 0, 5, 5)
    canvas.delete(b)
    c = canvas.create_oval(1, 1, 2, 2)
    assert (a, b, c) == (1, 2, 3)
    assert canvas.find_all() == (1, 3)


def test_defaults_per_type(canvas):
    line = canvas.create_line(0, 0, 1, 1)
    rect = canvas.create_rectangle(0, 0, 1, 1)
    poly = canvas.create_polygon(0, 0, 1, 1, 2, 0)
    text = canvas.create_text(5, 5, text="x")
    assert canvas.itemcget(line, "fill") == "black"
    assert canvas.itemcget(rect, "fill") == "" and canvas.itemcget(rect, "outline") == "black"
    assert canvas.itemcget(poly, "fill") == "black" and canvas.itemcget(poly, "outline") == ""
    assert canvas.itemcget(text, "fill") == "black" and canvas.itemcget(text, "anchor") == "center"


def test_coords_flat_pairs_and_floats(canvas):
    i = canvas.create_line([(0, 0), (10, 20)], (30, 40))
    assert canvas.coords(i) == [0.0, 0.0, 10.0, 20.0, 30.0, 40.0]
    canvas.coords(i, 1, 2, 3, 4)
    assert canvas.coords(i) == [1.0, 2.0, 3.0, 4.0]
    canvas.coords(i, [5, 6, 7, 8])
    assert canvas.coords(i) == [5.0, 6.0, 7.0, 8.0]


def test_tags_all_and_digit_strings(canvas):
    a = canvas.create_rectangle(0, 0, 1, 1, tags=("box", "red"))
    b = canvas.create_rectangle(0, 0, 1, 1, tags="box")
    canvas.create_line(0, 0, 1, 1)
    assert canvas.find_withtag("box") == (a, b)
    assert canvas.find_withtag(str(b)) == (b,)
    assert canvas.gettags(a) == ("box", "red")
    canvas.itemconfigure("box", fill="#ff0000")
    assert canvas.itemcget(b, "fill") == "#ff0000"
    canvas.delete("box")
    assert len(canvas.find_withtag("all")) == 1


def test_stacking_raise_lower(canvas):
    a = canvas.create_rectangle(0, 0, 1, 1)
    b = canvas.create_rectangle(0, 0, 1, 1, tags="t")
    c = canvas.create_rectangle(0, 0, 1, 1)
    canvas.tag_raise(a)
    assert canvas.find_all() == (b, c, a)
    canvas.tag_lower("t")
    assert canvas.find_all() == (b, c, a)
    canvas.tag_lower(a, c)
    assert canvas.find_all() == (b, a, c)
    canvas.lift(b)       # Canvas.lift is tag_raise
    assert canvas.find_all() == (a, c, b)


def test_itemconfigure_without_options_returns_the_options(canvas):
    i = canvas.create_text(0, 0, text="hi", fill="white")
    opts = canvas.itemconfigure(i)
    assert opts["text"][-1] == "hi" and opts["fill"][-1] == "white"


def test_move_scale_bbox(canvas):
    i = canvas.create_rectangle(10, 10, 20, 20, width=0)
    canvas.move(i, 5, -5)
    assert canvas.coords(i) == [15.0, 5.0, 25.0, 15.0]
    canvas.scale(i, 0, 0, 2, 2)
    assert canvas.coords(i) == [30.0, 10.0, 50.0, 30.0]
    x1, y1, x2, y2 = canvas.bbox(i)
    assert x1 <= 30 and y1 <= 10 and x2 >= 50 and y2 >= 30


def test_changes_notify_and_no_change_doesnt(canvas):
    host_calls = []
    canvas._tks_store.listeners.append(lambda: host_calls.append(1))
    i = canvas.create_line(0, 0, 1, 1)
    n = len(host_calls)
    canvas.coords(i, 0, 0, 1, 1)
    canvas.itemconfigure(i, fill="black")
    assert len(host_calls) == n
    canvas.itemconfigure(i, fill="red")
    assert len(host_calls) == n + 1


def test_bad_coords_raise(canvas):
    with pytest.raises(ValueError):
        canvas.create_rectangle(0, 0, 1)


def test_grid_fills_parent_and_configure_fires():
    root = tk.Frame(None)
    root._tks_mapped = True
    sizes = []
    f = tk.Frame(root)
    f.bind("<Configure>", lambda e: sizes.append((e.width, e.height)))
    f.grid(row=0, column=0, sticky="news")
    root._tks_set_geometry(0, 0, 300, 200)
    assert sizes[-1] == (300, 200)
    assert f.winfo_width() == 300 and f.winfo_ismapped()
    f.grid_remove()
    assert not f.winfo_ismapped()


def test_place_relative():
    root = tk.Frame(None)
    root._tks_mapped = True
    root._tks_set_geometry(0, 0, 400, 200)
    c = tk.Canvas(root)
    c.place(relx=0.5, rely=0, relwidth=0.5, relheight=1)
    assert c._tks_geom == (200, 0, 200, 200)


def test_after_and_cancel():
    root = tk.Frame(None)
    sch = scheduler.get()
    calls = []
    root.after(25, calls.append, 1)
    aid = root.after(50, calls.append, 2)
    root.after_cancel(aid)
    sch.advance(100)
    assert calls == [1]


def test_sequence_names():
    assert tk._norm_sequence("<Button-1>") == tk._norm_sequence("<ButtonPress-1>") == tk._norm_sequence("<1>")
    assert tk._norm_sequence("<Double-Button-1>") == tk._norm_sequence("<Double-1>")
    assert tk._norm_sequence("<B1-Motion>") == "<B1-Motion>"


def test_colors():
    assert colors.parse("#fff") == (255, 255, 255)
    assert colors.parse("#123456") == (0x12, 0x34, 0x56)
    assert colors.parse("#111122223333") == (0x11, 0x22, 0x33)
    assert colors.parse("gray50") == (128, 128, 128)
    assert colors.parse("") is None
    assert tk.Frame(None).winfo_rgb("#ff0000") == (65535, 0, 0)


def test_font_points_to_pixels(monkeypatch):
    monkeypatch.setenv("ZYNTHIAN_QT_TK_POINT_SCALE", str(96 / 72))
    assert fonts.parse(("Audiowide", 12, "bold")).px == 16
    assert fonts.parse(("Audiowide", -12)).px == 12
    assert fonts.parse("{DejaVu Sans} 9 italic").family == "DejaVu Sans"
    f = tk.font.Font(family="Audiowide", size=12, weight="bold")
    assert fonts.parse(f).bold and fonts.parse(str(f)).px == 16
    assert f.measure("abc") > 0 and f.metrics("linespace") > 0


def test_photo_image_put():
    img = tk.PhotoImage(width=4, height=2)
    img.put("#ff0000", to=(0, 0, 2, 2))
    img.put("{#00ff00 #0000ff}", to=(2, 0))
    assert img.get(1, 1) == (255, 0, 0)
    assert img.get(2, 0) == (0, 255, 0) and img.get(3, 0) == (0, 0, 255)
