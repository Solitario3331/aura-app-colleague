import json
import os
import re


def _clean(text):
    return re.sub(r"\s+", " ", text).strip()


def _snippet(cleaned, first_word, width):
    if len(cleaned) <= width:
        return cleaned
    pos = cleaned.lower().find(first_word.lower())
    if pos < 0:
        pos = 0
    start = max(0, pos - 30)
    end = start + width
    if end > len(cleaned):
        end = len(cleaned)
        start = end - width
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(cleaned) else ""
    return prefix + cleaned[start:end] + suffix


def search(chats_dir, query, limit=50, width=90):
    if not isinstance(query, str):
        return {}
    q = query.strip()
    if not q:
        return {}
    words = q.split()
    if not words:
        return {}
    if not isinstance(chats_dir, (str, os.PathLike)):
        return {}
    try:
        path = os.fspath(chats_dir)
    except TypeError:
        return {}
    if not os.path.isdir(path):
        return {}
    try:
        names = os.listdir(path)
    except OSError:
        return {}
    result = {}
    for name in names:
        if not name.endswith(".json"):
            continue
        sid = name[:-5]
        if not sid or not sid.isalnum():
            continue
        fpath = os.path.join(path, name)
        try:
            with open(fpath, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        messages = data.get("messages")
        if not isinstance(messages, list):
            continue
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            text = msg.get("text")
            if not isinstance(text, str):
                continue
            low = text.lower()
            if all(w.lower() in low for w in words):
                cleaned = _clean(text)
                result[sid] = _snippet(cleaned, words[0], width)
                break
        if len(result) >= limit:
            break
    return result
