"""'Atlas is using your PC' indicator: a soft breathing glow around every screen, a ring that follows the mouse,
and a floating status card with a Stop button.

Started by agent.py (pc tools) as its own process: pythonw pc_overlay.py <parent_pid>.
- Glow + ring are per-pixel-alpha layered windows (UpdateLayeredWindow): smooth, no flicker, click-through.
- Never in screenshots (WDA_EXCLUDEFROMCAPTURE), so the model does not see them.
- Stop button writes logs/pc_stop.flag (pc_control.check_stop reads it) and closes the overlay.
- Closes itself when the parent process ends.
"""
import ctypes
import math
import os
import sys
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
STOP_FLAG = ROOT / "logs" / "pc_stop.flag"
user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
try:
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    pass

user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p),
                                   wintypes.HANDLE, wintypes.DWORD]
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
user32.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.c_void_p, ctypes.c_void_p, wintypes.HDC,
                                       ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                wintypes.UINT]

GLOW = 46         # glow thickness in pixels
RING = 56         # mouse ring window size


def _look_colors():
    t = os.environ.get("AURA_THEME", "")
    try:
        f = ROOT / "theme.txt"
        if not t and f.exists():
            t = f.read_text(encoding="utf-8-sig").strip()
    except OSError:
        pass
    if t.lower() == "hermes":
        return {"acc": "#8088FA", "soft": "#B4B9FF", "alt": "#C08CFA", "bg": "#17181F", "fg": "#F2F3F8", "mute": "#9A9DAE"}
    return {"acc": "#4747FF", "soft": "#8A96FF", "alt": "#C447FF", "bg": "#0C0C17", "fg": "#ECEDFF", "mute": "#8F93B8"}

C = _look_colors()


def _rgb(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def _mix(a, b, t):
    a, b = _rgb(a), _rgb(b)
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _px(col, a):
    """One premultiplied BGRA pixel."""
    r, g, b = _rgb(col)
    a = max(0.0, min(1.0, a))
    return bytes((round(b * a), round(g * a), round(r * a), round(255 * a)))


def _monitors():
    out = []
    proc_t = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def cb(_h, _dc, r, _l):
        rc = r.contents
        out.append((rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top))
        return 1
    user32.EnumDisplayMonitors(None, None, proc_t(cb), 0)
    out.sort(key=lambda m: (m[0] != 0 or m[1] != 0, m[0], m[1]))
    return out


def _hwnd(win):
    win.update_idletasks()
    return user32.GetParent(win.winfo_id()) or win.winfo_id()


def _style(h, click_through):
    GWL_EXSTYLE = -20
    ex = user32.GetWindowLongW(h, GWL_EXSTYLE)
    ex |= 0x80000 | 0x80 | 0x08000000 | 0x8       # layered, toolwindow, noactivate, topmost
    if click_through:
        ex |= 0x20                                # transparent to the mouse
    user32.SetWindowLongW(h, GWL_EXSTYLE, ex)
    try:
        if not os.environ.get("PC_OVERLAY_CAPTURE"):  # test switch: let a screenshot see it
            user32.SetWindowDisplayAffinity(h, 0x11)  # not in screenshots / screen capture
    except Exception:
        pass


def _alive(pid):
    h = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    code = wintypes.DWORD()
    kernel32.GetExitCodeProcess(h, ctypes.byref(code))
    kernel32.CloseHandle(h)
    return code.value == 259  # STILL_ACTIVE


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


class BLEND(ctypes.Structure):
    _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("alpha", ctypes.c_ubyte), ("fmt", ctypes.c_ubyte)]


class Layer:
    """A click-through window showing a BGRA picture with real per-pixel transparency."""
    _screen_dc = None

    def __init__(self, root, x, y, w, h, pixels: bytes, click_through=True):
        if Layer._screen_dc is None:
            Layer._screen_dc = user32.GetDC(None)
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.geometry("%dx%d%+d%+d" % (w, h, x, y))
        self.hwnd = _hwnd(self.win)
        _style(self.hwnd, click_through=click_through)
        self.w, self.h, self.x, self.y = w, h, x, y
        bi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = ctypes.c_void_p()
        self.dc = gdi32.CreateCompatibleDC(Layer._screen_dc)
        bmp = gdi32.CreateDIBSection(Layer._screen_dc, ctypes.byref(bi), 0, ctypes.byref(bits), None, 0)
        gdi32.SelectObject(self.dc, bmp)
        self.bits = bits
        ctypes.memmove(bits, pixels, min(len(pixels), w * h * 4))
        self.alpha = -1
        self.show(255)

    def show(self, alpha, x=None, y=None):
        alpha = max(0, min(255, int(alpha)))
        moved = x is not None and (x != self.x or y != self.y)
        if alpha == self.alpha and not moved:
            return
        if x is not None:
            self.x, self.y = x, y
        self.alpha = alpha
        pt, size, src = wintypes.POINT(self.x, self.y), wintypes.SIZE(self.w, self.h), wintypes.POINT(0, 0)
        user32.UpdateLayeredWindow(self.hwnd, Layer._screen_dc, ctypes.byref(pt), ctypes.byref(size), self.dc,
                                   ctypes.byref(src), 0, ctypes.byref(BLEND(0, 0, alpha, 1)), 2)

    def paint(self, pixels: bytes, alpha, x, y):
        ctypes.memmove(self.bits, pixels, min(len(pixels), self.w * self.h * 4))
        self.alpha = -1
        self.show(alpha, x, y)

    def to_top(self):
        user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x0013)  # TOPMOST, NOMOVE|NOSIZE|NOACTIVATE


def _glow_px():
    """Pixel for each distance from the screen edge: bright thin line, then a soft fade inward."""
    out = []
    for d in range(GLOW + 1):
        t = d / GLOW
        a = 0.85 * (1 - t) ** 2.4
        if d < 2:
            a = 1.0 if d == 0 else 0.9
        col = C["soft"] if d < 2 else C["acc"]
        out.append(_px(col, a))
    return out


def _edge_layers(root, l, t, w, h):
    """4 thin strips (top, bottom, left, right). Corners blend because each pixel uses its distance to the nearest edge."""
    px, T = _glow_px(), GLOW
    out = []

    def row_tb(y):  # distance y from this edge, corners use the x distance when it is smaller
        k = min(y, w // 2)
        return b"".join(px[x] for x in range(k)) + px[y] * (w - 2 * k) + b"".join(px[x] for x in range(k - 1, -1, -1))

    top = b"".join(row_tb(y) for y in range(T))
    bottom = b"".join(row_tb(y) for y in range(T - 1, -1, -1))
    out.append(Layer(root, l, t, w, T, top))
    out.append(Layer(root, l, t + h - T, w, T, bottom))
    side_h = h - 2 * T
    if side_h > 0:
        left_row = b"".join(px[x] for x in range(T))
        right_row = b"".join(px[x] for x in range(T - 1, -1, -1))
        out.append(Layer(root, l, t + T, T, side_h, left_row * side_h))
        out.append(Layer(root, l + w - T, t + T, T, side_h, right_row * side_h))
    return out


def _ring_px():
    """A soft glowing ring with a bright core, for the mouse follower."""
    S, c = RING, (RING - 1) / 2
    R, data = 15.0, bytearray()
    for y in range(S):
        for x in range(S):
            d = math.hypot(x - c, y - c)
            line = max(0.0, 1 - abs(d - R) / 1.6)
            glow = 0.35 * math.exp(-((d - R) / 5.0) ** 2)
            dot = max(0.0, 1 - d / 3.2)
            a = max(line, glow, dot)
            col = C["soft"] if (line > glow or dot > 0) else C["acc"]
            data += _px(col, a)
    return bytes(data)


def _cursor():
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def _font(size, *names):
    for n in names + ("segoeui.ttf",):
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            pass
    return ImageFont.load_default()


def _bgra(img):
    """Premultiplied BGRA bytes for UpdateLayeredWindow."""
    r, g, b, a = img.convert("RGBa").split()
    return Image.merge("RGBa", (b, g, r, a)).tobytes()


class Card:
    """The floating status capsule: dark glass, the app icon, shimmering title, timer and Stop.
    Drawn with Pillow at 2x and scaled down, so every edge is smooth."""
    W, H, PAD, SS = 384, 60, 32, 2      # card size, room for the shadow, supersampling
    BTN = (292, 12, 372, 48)            # Stop button inside the card
    ORB, TX = 34, 58                    # orb diameter, text start

    def __init__(self, scale):
        self.k = scale * self.SS
        self.size = (round((self.W + 2 * self.PAD) * scale), round((self.H + 2 * self.PAD) * scale))
        bx1, by1, bx2, by2 = self.BTN
        self.button = tuple(round((v + self.PAD) * scale) for v in (bx1, by1, bx2, by2))
        self.big = (self.size[0] * self.SS, self.size[1] * self.SS)
        self.f_title = _font(self._s(14), "SegUIVar.ttf", "seguisb.ttf")
        self._weight(self.f_title, b"Semibold")
        self.f_sub = _font(self._s(11.5), "segoeui.ttf")
        self.f_btn = _font(self._s(12.5), "seguisb.ttf")
        self.base = self._base()
        self.icon = self._icon()

    @staticmethod
    def _weight(font, name):
        try:
            font.set_variation_by_name(name)
        except (OSError, ValueError, AttributeError):
            pass

    def _s(self, v):
        return round(v * self.k)

    def _box(self, x1, y1, x2, y2):
        p = self.PAD
        return [self._s(x1 + p), self._s(y1 + p), self._s(x2 + p), self._s(y2 + p)]

    def _mask(self, box, radius):
        m = Image.new("L", self.big, 0)
        ImageDraw.Draw(m).rounded_rectangle(box, radius, fill=255)
        return m

    def _fill(self, colour, mask, alpha=1.0):
        layer = Image.new("RGBA", mask.size, tuple(_rgb(colour)) + (0,))
        layer.putalpha(mask.point(lambda v: round(v * alpha)))
        return layer

    def _base(self):
        W, H, r = self.W, self.H, self.H / 2
        img = Image.new("RGBA", self.big, (0, 0, 0, 0))
        for dy, blur, alpha in ((12, 13, 0.42), (3, 4, 0.30)):          # wide soft shadow + tight contact shadow
            m = self._mask(self._box(3, dy, W - 3, H + dy), self._s(r))
            img.alpha_composite(self._fill("#000000", m.filter(ImageFilter.GaussianBlur(self._s(blur))), alpha))
        outer = self._mask(self._box(0, 0, W, H), self._s(r))
        inner = self._mask(self._box(1, 1, W - 1, H - 1), self._s(r - 1))
        img.paste((0, 0, 0, 0), (0, 0), outer)                          # no shadow showing through the glass
        img.alpha_composite(self._fill("#111114", outer, 0.96))
        ramp = Image.new("L", (1, 64))                                  # hairline: brighter at the top edge
        ramp.putdata([round(60 - 38 * min(1.0, i / 40)) for i in range(64)])
        top, bottom = self._box(0, 0, W, H)[1], self._box(0, 0, W, H)[3]
        light = Image.new("L", self.big, 0)
        light.paste(ramp.resize((self.big[0], bottom - top)), (0, top))
        edge = ImageChops.multiply(ImageChops.subtract(outer, inner), light)
        img.alpha_composite(self._fill("#FFFFFF", edge))
        return img

    def _icon(self):
        """The app icon of the current look (same picture as the taskbar)."""
        hermes = C["acc"] == "#8088FA"
        ico = ROOT / "app" / ("aura_pro3.ico" if hermes else "aura_icon4.ico")
        S = self._s(self.ORB)
        try:
            img = Image.open(ico)
            img.size = max(img.info.get("sizes", {img.size}))        # largest picture inside the .ico
            return img.convert("RGBA").resize((S, S), Image.LANCZOS)
        except (OSError, ValueError):
            return Image.new("RGBA", (S, S), (0, 0, 0, 0))

    def _orb(self, img, t):
        S = self._s(self.ORB)
        cx, cy = self._s(self.PAD + 13 + self.ORB / 2), self._s(self.PAD + self.H / 2)
        img.alpha_composite(self.icon, (cx - S // 2, cy - S // 2))

    def _title(self, img, text, x, y, t):
        """Title with a slow light sweep, so it reads as 'working'."""
        m = Image.new("L", self.big, 0)
        ImageDraw.Draw(m).text((x, y), text, font=self.f_title, fill=255, anchor="lm")
        img.alpha_composite(self._fill("#C9CAD3", m))
        band = self._s(90)
        row = Image.new("L", (64, 1))
        row.putdata([round(255 * math.sin(math.pi * i / 63) ** 2) for i in range(64)])
        width = round(self.f_title.getlength(text))
        pos = x - band + round(((t % 2.4) / 2.4) * (width + band))
        sweep = Image.new("L", self.big, 0)
        sweep.paste(row.resize((band, self.big[1])), (pos, 0))
        img.alpha_composite(self._fill("#FFFFFF", ImageChops.multiply(m, sweep)))

    def draw(self, t, seconds, hover, stopping):
        img = self.base.copy()
        self._orb(img, t)
        x, y = self._s(self.PAD + self.TX), self._s(self.PAD + self.H / 2)
        self._title(img, "Stopping\u2026" if stopping else "Atlas is using your PC", x, y - self._s(9), t)
        d = ImageDraw.Draw(img)
        sub = "%d:%02d  \u00b7  mouse to a corner stops" % divmod(int(seconds), 60)
        d.text((x, y + self._s(11)), sub, font=self.f_sub, fill="#80828F", anchor="lm")
        box = self._box(*self.BTN)
        h = box[3] - box[1]
        btn = Image.new("RGBA", self.big, (0, 0, 0, 0))
        ImageDraw.Draw(btn).rounded_rectangle(box, h / 2, fill=(255, 92, 108, 255) if hover else (255, 255, 255, 26))
        img.alpha_composite(btn)
        mid, sq = (box[1] + box[3]) / 2, self._s(4)
        gap = self._s(8)
        left = (box[0] + box[2]) / 2 - (sq * 2 + gap + d.textlength("Stop", font=self.f_btn)) / 2
        d.rounded_rectangle([left, mid - sq, left + sq * 2, mid + sq], self._s(2),
                            fill="#FFFFFF" if hover else "#FF6B7A")
        d.text((left + sq * 2 + gap, mid), "Stop", font=self.f_btn, fill="#FFFFFF", anchor="lm")
        return _bgra(img.resize(self.size, Image.LANCZOS))


class Overlay:
    def __init__(self, parent_pid):
        self.pid = parent_pid
        self.root = tk.Tk()
        self.root.withdraw()
        self.phase, self.n, self.fade = 0.0, 0, 0.0
        mons = _monitors() or [(0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight())]
        self.layers = []
        for m in mons:
            self.layers += _edge_layers(self.root, *m)
        cx, cy = _cursor()
        self.ring = Layer(self.root, cx - RING // 2, cy - RING // 2, RING, RING, _ring_px())
        self._card(*mons[0])
        self.tick()
        self.root.mainloop()

    def _card(self, l, t, w, h):
        try:
            scale = max(1.0, user32.GetDpiForSystem() / 96)
        except AttributeError:
            scale = 1.0
        self.card = Card(scale)
        cw, ch = self.card.size
        self.cx, self.cy = l + (w - cw) // 2, t + h - ch - round(60 * scale)
        self.rise = round(24 * scale)
        self.start, self.hover, self.stopping, self.was_down = time.monotonic(), False, False, False
        self.panel = Layer(self.root, self.cx, self.cy + self.rise, cw, ch,
                           self.card.draw(0, 0, False, False))
        self.panel.show(0)
        self.solid = False                                  # True only while the mouse is on Stop

    def _mouse(self, x, y):
        """Hover and click on Stop (polled: the layered window has no Tk widgets)."""
        bx1, by1, bx2, by2 = self.card.button
        px, py = x - self.panel.x, y - self.panel.y
        self.hover = bx1 <= px <= bx2 and by1 <= py <= by2
        if self.hover != self.solid:                        # everywhere else clicks go through the card
            self.solid = self.hover
            ex = user32.GetWindowLongW(self.panel.hwnd, -20)
            user32.SetWindowLongW(self.panel.hwnd, -20, ex & ~0x20 if self.solid else ex | 0x20)
        down = bool(user32.GetAsyncKeyState(0x01) & 0x8000) or bool(user32.GetAsyncKeyState(0x02) & 0x8000)
        if down and not self.was_down and self.hover and not self.stopping:
            self.stop()
        self.was_down = down

    def tick(self):
        self.n += 1
        if self.n % 15 == 0 and not _alive(self.pid):
            self.root.destroy()
            return
        self.fade = min(1.0, self.fade + 0.06)              # gentle fade-in at the start
        self.phase += 0.045
        s = (1 - math.cos(self.phase)) / 2                  # smooth 0..1 breathing (~2.3 s)
        a = self.fade * (150 + 105 * s)
        for lay in self.layers:
            lay.show(a)
        cx, cy = _cursor()
        self.ring.show(self.fade * 255, cx - RING // 2, cy - RING // 2)
        self._mouse(cx, cy)
        if self.n % 2 == 0:                                  # card: slide up + live animation
            t = time.monotonic() - self.start
            lift = round(self.rise * (1 - self.fade) ** 3)
            self.panel.paint(self.card.draw(t, t, self.hover, self.stopping), self.fade * 255, self.cx, self.cy + lift)
        if self.n % 60 == 0:                                 # stay above windows the work brings to the front
            for lay in self.layers + [self.ring, self.panel]:
                lay.to_top()
        self.root.after(16, self.tick)

    def stop(self):
        try:
            STOP_FLAG.parent.mkdir(exist_ok=True)
            STOP_FLAG.write_text("stop", encoding="utf-8")
        except OSError:
            pass
        self.stopping = True
        self.root.after(700, self.root.destroy)


if __name__ == "__main__":
    Overlay(int(sys.argv[1]) if len(sys.argv) > 1 else os.getppid())
