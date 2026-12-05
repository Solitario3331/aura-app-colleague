"""Atlas controls the PC: screenshots, mouse and keyboard (Windows, ctypes only, no extra packages).

Safety: before every action the mouse position is checked; if the user shoved the mouse into any screen
corner, everything stops (StopRequested). Coordinates from the model are 0..1000 of the screenshot.
"""
import base64
import ctypes
import io
import time
from ctypes import wintypes

import pc_logic

user32 = ctypes.WinDLL("user32", use_last_error=True)
try:  # real pixels on high-DPI screens (must happen before any size is read)
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    pass

SHOT_MAX_W = 1920          # longest side of the picture the model sees (4K screens were unreadable at 1280)
LAST = {"monitor": 0, "view": None, "marks": {}}   # what the last picture showed (clicks use it)


class StopRequested(Exception):
    pass


# ---------- monitors ----------
def monitors() -> list[tuple[int, int, int, int]]:
    """(left, top, width, height) of every monitor, primary first."""
    out = []
    proc_t = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def cb(_h, _dc, r, _l):
        rc = r.contents
        out.append((rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top))
        return 1
    user32.EnumDisplayMonitors(None, None, proc_t(cb), 0)
    out.sort(key=lambda m: (m[0] != 0 or m[1] != 0, m[0], m[1]))  # primary (0,0) first
    return out or [(0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))]


def cursor() -> tuple[int, int]:
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


STOP_FLAG = __import__("pathlib").Path(__file__).resolve().parent.parent / "logs" / "pc_stop.flag"
_OVERLAY = {"proc": None}


def start_overlay() -> None:
    """Show the 'Atlas is using your PC' frame + Stop pill (once per task; it closes when this process ends)."""
    import os
    import subprocess
    import sys
    if _OVERLAY["proc"] is not None:
        return
    try:
        STOP_FLAG.unlink(missing_ok=True)
        exe = sys.executable
        if exe.lower().endswith("python.exe"):
            exe = exe[:-10] + "pythonw.exe"
        _OVERLAY["proc"] = subprocess.Popen([exe, str(STOP_FLAG.parent.parent / "src" / "pc_overlay.py"), str(os.getpid())],
                                            creationflags=0x08000000)
        time.sleep(0.4)  # let it appear before the first action
    except Exception:
        _OVERLAY["proc"] = False


def stop_overlay() -> None:
    p = _OVERLAY["proc"]
    if p:
        try:
            p.terminate()
        except Exception:
            pass
    _OVERLAY["proc"] = None


def check_stop() -> None:
    if STOP_FLAG.exists():
        raise StopRequested("Stopped: the user pressed Stop.")
    if pc_logic.in_corner(cursor(), monitors()):
        raise StopRequested("Stopped: the mouse was moved into a screen corner (emergency stop).")


def _rect(monitor=None) -> tuple[int, int, int, int]:
    """The area x/y 0-1000 refer to: the last picture (a whole monitor or a zoomed part), or a given monitor."""
    if monitor is None:
        return LAST.get("view") or monitors()[0]
    mons = monitors()
    try:
        i = int(monitor)
    except (TypeError, ValueError):
        i = LAST["monitor"]
    return mons[i] if 0 <= i < len(mons) else mons[0]


def _font(size):
    from PIL import ImageFont
    for f in ("segoeuib.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def screenshot(monitor=0, zoom=None) -> tuple[str, str]:
    """Picture of one monitor, or a zoomed part of the last picture (zoom = (x, y, level), x/y 0-1000).
    Clickable things get small numbered tags (pc_marks) so the model can click by number.
    Returns (base64 jpeg, text for the model incl. the list of numbers)."""
    from PIL import ImageDraw, ImageGrab
    import pc_marks
    mons = monitors()
    if zoom:
        i = LAST["monitor"] if 0 <= LAST["monitor"] < len(mons) else 0
        ml, mt, mw, mh = mons[i]
        cx, cy = pc_logic.to_screen(zoom[0], zoom[1], _rect())
        lvl = max(1.5, min(4.0, float(zoom[2] or 2.5)))
        vw, vh = round(mw / lvl), round(mh / lvl)
        l = min(max(ml, cx - vw // 2), ml + mw - vw)
        t = min(max(mt, cy - vh // 2), mt + mh - vh)
        w, h = vw, vh
    else:
        try:
            i = int(monitor)
        except (TypeError, ValueError):
            i = 0
        if not 0 <= i < len(mons):
            i = 0
        l, t, w, h = mons[i]
    LAST["monitor"], LAST["view"] = i, (l, t, w, h)
    img = ImageGrab.grab(bbox=(l, t, l + w, t + h), all_screens=True).convert("RGB")
    k = min(SHOT_MAX_W / max(w, h), 2.0)            # zoomed parts are shown bigger (up to 2x)
    if abs(k - 1) > 0.01:
        img = img.resize((round(w * k), round(h * k)))
    d = ImageDraw.Draw(img, "RGBA")
    marks = pc_marks.find((l, t, w, h))
    LAST["marks"] = {m["n"]: m for m in marks}
    fs = max(13, round(img.width / 110))
    font = _font(fs)
    for m in marks:
        x1, y1, x2, y2 = [round(v * k) for v in (m["box"][0] - l, m["box"][1] - t, m["box"][2] - l, m["box"][3] - t)]
        d.rectangle((x1, y1, x2, y2), outline=(255, 200, 0, 170), width=1)
        lab = str(m["n"])
        tw = d.textlength(lab, font=font)
        d.rectangle((x1, y1, x1 + tw + 6, y1 + fs + 4), fill=(255, 200, 0, 235))
        d.text((x1 + 3, y1 + 1), lab, fill=(0, 0, 0), font=font)
    cx, cy = cursor()
    if l <= cx < l + w and t <= cy < t + h:
        x, y = (cx - l) * k, (cy - t) * k
        d.ellipse((x - 14, y - 14, x + 14, y + 14), outline=(255, 0, 0), width=3)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    where = ("a ZOOMED part (%dx%d px) of monitor %d" % (w, h, i)) if zoom else ("monitor %d of %d (%dx%d)" % (i, len(mons), w, h))
    note = ("Screenshot of %s. Yellow numbered tags mark things you can click: prefer mouse_click with element=<number>. "
            "For anything without a tag give x and y from 0 to 1000 of THIS picture (0,0 top-left, 1000,1000 bottom-right). "
            "If something is small or unclear, use zoom_in first. The red ring is the mouse." % where)
    if marks:
        note += " Tags: " + pc_marks.as_text(marks)
    return base64.b64encode(buf.getvalue()).decode("ascii"), note


# ---------- input ----------
ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


M_LDOWN, M_LUP, M_RDOWN, M_RUP, M_MDOWN, M_MUP, M_WHEEL = 0x2, 0x4, 0x8, 0x10, 0x20, 0x40, 0x800
K_UP, K_UNICODE, K_EXT = 0x2, 0x4, 0x1
EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B}


def _send(*inputs) -> None:
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def _mouse(flags, data=0) -> INPUT:
    i = INPUT(type=0)
    i.u.mi = MOUSEINPUT(0, 0, ctypes.c_ulong(data & 0xFFFFFFFF).value, flags, 0, 0)
    return i


def _key(vk=0, scan=0, flags=0) -> INPUT:
    i = INPUT(type=1)
    i.u.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    return i


def _move(px, py) -> None:
    """Glide the mouse there (short, visible), so the user can see what Atlas does."""
    # Real mouse input (SendInput), not SetCursorPos: Windows then shows the pointer even if it was hidden
    # ("hide pointer while typing"). Eased glide, 0.25-0.6 s by distance, so the eye can follow it.
    sx, sy = cursor()
    vx, vy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    vw, vh = max(2, user32.GetSystemMetrics(78)), max(2, user32.GetSystemMetrics(79))
    dist = ((px - sx) ** 2 + (py - sy) ** 2) ** 0.5
    dur = min(0.6, 0.25 + dist / 4000)
    steps = max(2, int(dur / 0.008))
    t0 = time.perf_counter()
    for k in range(1, steps + 1):
        t = k / steps
        e = t * t * (3 - 2 * t)                       # smooth start + smooth stop
        x, y = sx + (px - sx) * e, sy + (py - sy) * e
        i = INPUT(type=0)
        i.u.mi = MOUSEINPUT(round((x - vx) * 65535 / (vw - 1)), round((y - vy) * 65535 / (vh - 1)), 0,
                            0x0001 | 0x8000 | 0x4000, 0, 0)   # MOVE | ABSOLUTE | VIRTUALDESK
        _send(i)
        wait = t0 + dur * t - time.perf_counter()
        if wait > 0:
            time.sleep(wait)
    user32.SetCursorPos(px, py)                       # exact final pixel


def element_point(n):
    """Centre of numbered tag n from the last picture, or None."""
    try:
        m = LAST["marks"].get(int(float(n)))
    except (TypeError, ValueError):
        m = None
    return m["center"] if m else None


def click(x, y, button="left", clicks=1, monitor=None, element=None) -> str:
    check_stop()
    if element not in (None, "", 0, "0"):
        pt = element_point(element)
        if not pt:
            return "NOT DONE: there is no tag %s on the last picture. Look again (look_at_screen) and use a number you see." % element
        px, py = pt
    elif x in (None, "") or y in (None, ""):
        return "NOT DONE: give element=<tag number> or x and y."
    else:
        px, py = pc_logic.to_screen(x, y, _rect(monitor))
    _move(px, py)
    check_stop()
    down, up = {"right": (M_RDOWN, M_RUP), "middle": (M_MDOWN, M_MUP)}.get(str(button).lower(), (M_LDOWN, M_LUP))
    n = max(1, min(3, int(clicks or 1)))
    for _ in range(n):
        _send(_mouse(down), _mouse(up))
        time.sleep(0.05)
    return "Clicked (%s x%d) at %d,%d." % (button, n, px, py)


def move(x, y, monitor=None) -> str:
    check_stop()
    px, py = pc_logic.to_screen(x, y, _rect(monitor))
    _move(px, py)
    return "Mouse moved to %d,%d." % (px, py)


def drag(x1, y1, x2, y2, monitor=None) -> str:
    check_stop()
    r = _rect(monitor)
    a, b = pc_logic.to_screen(x1, y1, r), pc_logic.to_screen(x2, y2, r)
    _move(*a)
    _send(_mouse(M_LDOWN))
    time.sleep(0.08)
    _move(*b)
    time.sleep(0.08)
    _send(_mouse(M_LUP))
    return "Dragged from %d,%d to %d,%d." % (a + b)


def scroll(amount, x=None, y=None, monitor=None) -> str:
    """amount > 0 scrolls down by that many notches, < 0 up."""
    check_stop()
    if x not in (None, "") and y not in (None, ""):
        _move(*pc_logic.to_screen(x, y, _rect(monitor)))
    n = max(-30, min(30, int(float(amount))))
    _send(_mouse(M_WHEEL, -120 * n))
    return "Scrolled %s %d." % ("down" if n > 0 else "up", abs(n))


def type_text(text: str) -> str:
    check_stop()
    text = str(text)
    time.sleep(0.25)  # a window that was just focused/opened drops the first keys otherwise
    for idx, ch in enumerate(text):
        if idx % 40 == 0:
            check_stop()
        if ch == "\n":
            _send(_key(0x0D), _key(0x0D, flags=K_UP))
        elif ch == "\t":
            _send(_key(0x09), _key(0x09, flags=K_UP))
        else:
            data = ch.encode("utf-16-le")
            for j in range(0, len(data), 2):  # emoji = two UTF-16 units
                unit = int.from_bytes(data[j:j + 2], "little")
                _send(_key(scan=unit, flags=K_UNICODE), _key(scan=unit, flags=K_UNICODE | K_UP))
        time.sleep(0.015)
    return "Typed %d characters." % len(text)


def press_keys(combo: str) -> str:
    check_stop()
    vks = pc_logic.parse_keys(combo)
    downs = [_key(v, flags=K_EXT if v in EXTENDED else 0) for v in vks]
    ups = [_key(v, flags=(K_EXT if v in EXTENDED else 0) | K_UP) for v in reversed(vks)]
    _send(*downs)
    time.sleep(0.03)
    _send(*ups)
    return "Pressed %s." % combo
