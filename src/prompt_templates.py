import json
import os
import re


def clean_name(name):
    s = str(name) if name is not None else ""
    s = s.lower().strip()
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"[^a-z0-9\-_]", "", s)
    s = re.sub(r"-+", "-", s)
    s = s.strip("-_")
    s = s[:30]
    s = s.rstrip("-_")
    if not s:
        raise ValueError("invalid name")
    return s


def _write(path, data):
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    seen = set()
    out = []
    for item in data:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        text = item.get("text")
        if not isinstance(name, str) or not isinstance(text, str):
            continue
        if not name or not text:
            continue
        if name in seen:
            continue
        seen.add(name)
        out.append({"name": name, "text": text})
    return out


def add(path, name, text):
    cname = clean_name(name)
    t = str(text) if text is not None else ""
    t = t.strip()
    if not t:
        raise ValueError("empty text")
    if len(t) > 4000:
        raise ValueError("text too long")
    items = load(path)
    for it in items:
        if it["name"] == cname:
            it["text"] = t
            _write(path, items)
            return items
    if len(items) >= 50:
        raise ValueError("limit reached")
    items.append({"name": cname, "text": t})
    _write(path, items)
    return items


def remove(path, name):
    try:
        cname = clean_name(name)
    except ValueError:
        return False
    items = load(path)
    new = []
    found = False
    for it in items:
        if it["name"] == cname and not found:
            found = True
            continue
        new.append(it)
    if not found:
        return False
    _write(path, new)
    return True


def get(path, name):
    try:
        cname = clean_name(name)
    except ValueError:
        return ""
    for it in load(path):
        if it["name"] == cname:
            return it["text"]
    return ""
