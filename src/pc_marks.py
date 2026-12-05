"""Find clickable things on the screen (Windows UI Automation) so the model can click by NUMBER instead of guessing pixels.

find(rect) -> list of {"n", "name", "kind", "box": (l, t, r, b) screen pixels, "center": (x, y)}
Only elements that are really visible at their centre (not hidden behind another window) are kept.
Works for normal apps, Explorer, the taskbar, browsers/Electron apps; NOT for things drawn on a canvas
(game screens, ComfyUI's node graph): there the model uses x/y or zoom.
"""
import ctypes
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.WindowFromPoint.argtypes = [ctypes.c_longlong]
user32.WindowFromPoint.restype = ctypes.c_void_p
user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
user32.GetAncestor.restype = ctypes.c_void_p
user32.GetForegroundWindow.restype = ctypes.c_void_p

KINDS = {"ButtonControl": "button", "EditControl": "text box", "MenuItemControl": "menu item",
         "ListItemControl": "list item", "TabItemControl": "tab", "HyperlinkControl": "link",
         "CheckBoxControl": "checkbox", "RadioButtonControl": "radio", "ComboBoxControl": "dropdown",
         "TreeItemControl": "tree item", "SplitButtonControl": "button", "MenuBarControl": None,
         "DataItemControl": "item", "SliderControl": "slider", "DocumentControl": None}
MAX_N = 90


def _root_at(x, y):
    h = user32.WindowFromPoint(ctypes.c_longlong((y << 32) | (x & 0xFFFFFFFF)))
    return user32.GetAncestor(h, 2) if h else None   # GA_ROOT


def find(rect, budget=2.0):
    try:
        import uiautomation as auto
    except Exception:
        return []
    l, t, w, h = rect
    r, b = l + w, t + h
    start, found, seen = time.time(), [], set()
    try:
        with auto.UIAutomationInitializerInThread():
            auto.SetGlobalSearchTimeout(1)
            tops = auto.GetRootControl().GetChildren()
            fg = user32.GetForegroundWindow()
            tops.sort(key=lambda c: 0 if c.NativeWindowHandle == fg else 1)   # the window being worked in first
            for top in tops:
                if time.time() - start > budget or len(found) >= MAX_N:
                    break
                try:
                    tr = top.BoundingRectangle
                    if tr.right <= l or tr.left >= r or tr.bottom <= t or tr.top >= b or tr.width() < 20:
                        continue
                    top_h = top.NativeWindowHandle
                except Exception:
                    continue
                for c, _depth in auto.WalkControl(top, maxDepth=30):
                    if time.time() - start > budget or len(found) >= MAX_N:
                        break
                    try:
                        kind = KINDS.get(c.ControlTypeName)
                        if not kind:
                            continue
                        br = c.BoundingRectangle
                        if br.width() < 6 or br.height() < 6 or br.width() * br.height() > w * h * 0.3:
                            continue
                        cx, cy = (br.left + br.right) // 2, (br.top + br.bottom) // 2
                        if not (l <= cx < r and t <= cy < b) or c.IsOffscreen:
                            continue
                        key = (br.left // 4, br.top // 4, br.right // 4, br.bottom // 4)
                        if key in seen:
                            continue
                        root = _root_at(cx, cy)
                        if top_h and root and root != top_h:
                            continue          # covered by another window
                        seen.add(key)
                        name = "".join(ch for ch in (c.Name or c.AutomationId or "") if ch.isprintable()).strip()[:50]
                        found.append({"name": name, "kind": kind, "box": (br.left, br.top, br.right, br.bottom),
                                      "center": (cx, cy)})
                    except Exception:
                        continue
    except Exception:
        pass
    for i, e in enumerate(found, 1):
        e["n"] = i
    return found


def as_text(marks, limit=90):
    """Short list for the model: '7 button "Save"'."""
    out = []
    for e in marks[:limit]:
        out.append('%d %s "%s"' % (e["n"], e["kind"], e["name"]) if e["name"] else "%d %s" % (e["n"], e["kind"]))
    return "; ".join(out)
