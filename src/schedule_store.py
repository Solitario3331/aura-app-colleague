"""Scheduled tasks and reminders of the Atlas app, kept in schedules.json next to the app.
Item: {"id", "text", "when" (see schedule_logic), "act": "remind"|"task", "mode": "local"|"claude",
       "created", "last" (None until it ran), "on": bool}"""
import json
import os
import secrets
import threading
import time
from pathlib import Path

LOCK = threading.Lock()


def _load(path) -> list:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        items = data.get("items") if isinstance(data, dict) else None
        return [x for x in items if isinstance(x, dict) and isinstance(x.get("id"), str)] if isinstance(items, list) else []
    except (OSError, ValueError):
        return []


def _save(path, items) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"items": items}, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def load(path) -> list:
    with LOCK:
        return _load(path)


def add(path, text, when, act="task", mode="local", now=None) -> str:
    import schedule_logic
    text = " ".join(str(text or "").split())[:500]
    if not text or not schedule_logic.is_valid(when):
        return ""
    item = {"id": secrets.token_hex(4), "text": text, "when": when, "act": "remind" if act == "remind" else "task",
            "mode": "claude" if mode == "claude" else "local", "created": now or time.time(), "last": None, "on": True}
    with LOCK:
        items = _load(path)
        items.append(item)
        _save(path, items)
    return item["id"]


def update(path, item_id, **changes) -> bool:
    with LOCK:
        items = _load(path)
        for it in items:
            if it["id"] == item_id:
                it.update(changes)
                _save(path, items)
                return True
    return False


def remove(path, item_id) -> bool:
    with LOCK:
        items = _load(path)
        keep = [x for x in items if x["id"] != item_id]
        if len(keep) == len(items):
            return False
        _save(path, keep)
        return True


def take_due(path, now=None) -> list:
    """Items due now; marks each as run (and turns off one-time ones) BEFORE returning, so nothing runs twice."""
    import schedule_logic
    now = now or time.time()
    out = []
    with LOCK:
        items = _load(path)
        for it in items:
            if not it.get("on"):
                continue
            last = it.get("last") or it.get("created") or now
            if schedule_logic.is_due(it.get("when"), last, now):
                it["last"] = now
                if (it.get("when") or {}).get("kind") == "once":
                    it["on"] = False
                out.append(dict(it))
        if out:
            _save(path, items)
    return out
