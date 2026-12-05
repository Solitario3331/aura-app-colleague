"""Claude PreToolUse hook (Atlas mode): saves a file's old version before Write/Edit changes it, so the
chat turn can be undone. The app points AURA_UNDO_PTR at a small file holding the current turn's journal
folder. Never blocks the tool: any problem is ignored and the hook exits 0 without output."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main() -> None:
    try:
        ptr = os.environ.get("AURA_UNDO_PTR")
        if not ptr:
            return
        journal = Path(ptr).read_text(encoding="utf-8").strip()
        if not journal:
            return
        data = json.loads(sys.stdin.read() or "{}")
        tin = data.get("tool_input") or {}
        path = tin.get("file_path") or tin.get("notebook_path")
        if path:
            import undo_journal
            undo_journal.record(journal, path)
    except Exception:
        pass


if __name__ == "__main__":
    main()
