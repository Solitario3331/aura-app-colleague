import json
import time
import uuid
from pathlib import Path


def _clean(text: str) -> str:
    s = " ".join(text.split())
    s = s[:300]
    return s.strip()


def _new_id(existing_ids: set) -> str:
    while True:
        i = uuid.uuid4().hex[:8]
        if i not in existing_ids:
            return i


def _save(path, items):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"items": items}, f, ensure_ascii=False)


def load(path) -> list:
    p = Path(path)
    if not p.exists():
        return []
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return []
    if not isinstance(data, dict):
        return []
    items = data.get("items")
    if not isinstance(items, list):
        return []
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        if not isinstance(it.get("id"), str):
            continue
        if not isinstance(it.get("text"), str):
            continue
        out.append({"id": it["id"], "text": it["text"], "t": it.get("t")})
    return out


def add(path, text, max_items=100, now=None) -> str | None:
    cleaned = _clean(text)
    if not cleaned:
        return None
    items = load(path)
    ts = now if now is not None else time.time()

    # check duplicate ignoring case
    for it in items:
        if it["text"].lower() == cleaned.lower():
            items.remove(it)
            it["t"] = ts
            items.append(it)
            if len(items) > max_items:
                items = items[-max_items:]
            _save(path, items)
            return it["id"]

    existing_ids = {it["id"] for it in items}
    new_id = _new_id(existing_ids)
    items.append({"id": new_id, "text": cleaned, "t": ts})
    if len(items) > max_items:
        items = items[-max_items:]
    _save(path, items)
    return new_id


def remove(path, item_id) -> bool:
    items = load(path)
    new_items = [it for it in items if it["id"] != item_id]
    if len(new_items) == len(items):
        return False
    _save(path, new_items)
    return True


def clear(path) -> int:
    p = Path(path)
    if not p.exists():
        return 0
    items = load(path)
    n = len(items)
    _save(path, [])
    return n


def as_prompt(path, max_chars=2000) -> str:
    items = load(path)
    if not items:
        return ""
    # newest first
    lines = [f"- {it['text']}" for it in reversed(items)]
    result = []
    total = 0
    for line in lines:
        if not result:
            if len(line) <= max_chars:
                result.append(line)
                total = len(line)
            else:
                return ""
        else:
            new_total = total + 1 + len(line)
            if new_total <= max_chars:
                result.append(line)
                total = new_total
            else:
                break
    return "\n".join(result)
