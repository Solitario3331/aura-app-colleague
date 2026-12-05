import re


def _num(v):
    if isinstance(v, bool):
        raise ValueError(f"Cannot convert {v!r} to a number")
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip())
        except ValueError:
            raise ValueError(f"Cannot convert {v!r} to a number")
    raise ValueError(f"Cannot convert {v!r} to a number")


def to_screen(x, y, rect):
    left, top, width, height = rect
    fx = max(0.0, min(1000.0, _num(x)))
    fy = max(0.0, min(1000.0, _num(y)))
    px = left + int(round(fx / 1000.0 * (width - 1)))
    py = top + int(round(fy / 1000.0 * (height - 1)))
    return (px, py)


_KEYS = {
    "ctrl": 0x11, "control": 0x11,
    "shift": 0x10,
    "alt": 0x12,
    "win": 0x5B, "windows": 0x5B, "cmd": 0x5B,
    "enter": 0x0D, "return": 0x0D,
    "esc": 0x1B, "escape": 0x1B,
    "tab": 0x09,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E, "del": 0x2E,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "insert": 0x2D,
}
for _i in range(1, 13):
    _KEYS["f%d" % _i] = 0x70 + _i - 1


def parse_keys(combo):
    if combo is None or not str(combo).strip():
        raise ValueError("Empty key combo")
    parts = [p.strip() for p in str(combo).split("+")]
    out = []
    for p in parts:
        if p == "":
            raise ValueError(f"Empty key part in combo: {combo!r}")
        name = p.lower()
        if name in _KEYS:
            out.append(_KEYS[name])
        elif re.fullmatch(r"[a-z]", name):
            out.append(ord(name.upper()))
        elif re.fullmatch(r"[0-9]", name):
            out.append(ord(name))
        else:
            raise ValueError(f"Unknown key name: {p}")
    return out


_RISKY = [
    "send", "buy", "purchase", "pay", "payment", "checkout", "order", "delete",
    "remove", "submit", "post", "publish", "transfer", "uninstall", "format",
    "confirm", "sign", "subscribe", "unsubscribe", "accept", "approve",
    "erase", "trash", "wipe",
]
_ENDINGS = ("", "s", "es", "ed", "d", "ing", "ment")


def _risky_forms():
    forms = set()
    for r in _RISKY:
        for e in _ENDINGS:
            forms.add(r + e)
        if r.endswith("e"):
            forms.add(r[:-1] + "ing")
    return forms


_RISKY_FORMS = _risky_forms()


def is_risky(target):
    if not target:
        return False
    words = re.split(r"[^a-z]+", str(target).lower())
    return any(w in _RISKY_FORMS for w in words if w)


_CONFIRM_EXACT = {
    "yes", "y", "yeah", "yep", "ok", "okay", "sure", "go", "go ahead",
    "do it", "confirm", "confirmed", "send it", "yes send it", "yes do it",
    "yes please", "proceed", "approved",
}
_CONFIRM_PHRASES = ("i confirm", "you can send", "go ahead and")


def user_confirmed(request):
    if not request:
        return False
    s = str(request).strip().lower()
    s = s.rstrip(".!?, ").strip()
    if not s:
        return False
    if s in _CONFIRM_EXACT:
        return True
    norm = " ".join(re.findall(r"[a-z0-9']+", s))
    padded = " " + norm + " "
    for ph in _CONFIRM_PHRASES:
        if " " + ph + " " in padded:
            return True
    return False


def in_corner(pos, rects, margin=4):
    if not rects:
        return False
    x, y = pos
    for (left, top, width, height) in rects:
        corners = (
            (left, top),
            (left + width - 1, top),
            (left, top + height - 1),
            (left + width - 1, top + height - 1),
        )
        for cx, cy in corners:
            if abs(x - cx) <= margin and abs(y - cy) <= margin:
                return True
    return False
