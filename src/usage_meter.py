import json
import time
from datetime import datetime
from pathlib import Path


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _valid_line(obj):
    if not isinstance(obj, dict):
        return False
    if "k" not in obj or obj["k"] not in ("local", "claude"):
        return False
    if "t" not in obj or not _is_number(obj["t"]):
        return False
    if "c" in obj and not _is_number(obj["c"]):
        return False
    if "n" in obj and not _is_number(obj["n"]):
        return False
    return True


def add(path, kind, cost=0.0, tokens=0, when=None):
    if kind not in ("local", "claude"):
        raise ValueError("kind must be 'local' or 'claude'")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    t = when if when is not None else time.time()
    c = float(cost) if cost > 0 else 0.0
    n = int(tokens) if tokens > 0 else 0
    line = json.dumps({"t": t, "k": kind, "c": c, "n": n})
    with open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def totals(path, since=0.0):
    path = Path(path)
    result = {"local": 0, "claude": 0, "cost": 0.0, "claude_tokens": 0, "local_tokens": 0}
    if not path.exists():
        return result
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except (json.JSONDecodeError, ValueError):
                continue
            if not _valid_line(obj):
                continue
            if obj["t"] < since:
                continue
            k = obj["k"]
            c = obj.get("c", 0)
            n = obj.get("n", 0)
            if k == "local":
                result["local"] += 1
                result["local_tokens"] += n
            else:
                result["claude"] += 1
                result["cost"] += c
                result["claude_tokens"] += n
    result["cost"] = round(result["cost"], 4)
    return result


def month_start(ts):
    dt = datetime.fromtimestamp(ts)
    first = dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return first.timestamp()


def trim(path, keep_after):
    path = Path(path)
    if not path.exists():
        return 0
    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()
    kept = []
    removed = 0
    for line in lines:
        stripped = line.strip()
        if not stripped:
            removed += 1
            continue
        try:
            obj = json.loads(stripped)
        except (json.JSONDecodeError, ValueError):
            removed += 1
            continue
        if not _valid_line(obj):
            removed += 1
            continue
        if obj["t"] >= keep_after:
            kept.append(line if line.endswith("\n") else line + "\n")
        else:
            removed += 1
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(kept)
    return removed
