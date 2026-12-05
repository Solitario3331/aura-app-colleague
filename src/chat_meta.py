import json
import os
import re


def _validate_sid(sid):
    if not isinstance(sid, str) or not sid or not sid.isalnum():
        raise ValueError("invalid sid")


def _path(chats_dir, sid):
    return os.path.join(os.fspath(chats_dir), f"{sid}.json")


def _load(chats_dir, sid):
    path = _path(chats_dir, sid)
    if not os.path.isfile(path):
        raise KeyError(sid)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save(chats_dir, sid, data):
    path = _path(chats_dir, sid)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def set_pinned(chats_dir, sid, on):
    _validate_sid(sid)
    data = _load(chats_dir, sid)
    if on:
        data["pinned"] = True
    else:
        data.pop("pinned", None)
    _save(chats_dir, sid, data)
    return bool(on)


def rename(chats_dir, sid, title):
    _validate_sid(sid)
    title = "" if title is None else str(title)
    title = re.sub(r"\s+", " ", title).strip()
    title = title[:60].rstrip()
    if not title:
        raise ValueError("empty title")
    data = _load(chats_dir, sid)
    data["title"] = title
    _save(chats_dir, sid, data)
    return title


def is_pinned(chats_dir, sid):
    try:
        if not isinstance(sid, str) or not sid or not sid.isalnum():
            return False
        path = _path(chats_dir, sid)
        if not os.path.isfile(path):
            return False
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return False
        return data.get("pinned") is True
    except Exception:
        return False
