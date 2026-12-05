"""Atlas memory from the command line (used by Atlas mode to save facts about the user).
  python memory_cli.py add "fact"   |   python memory_cli.py list   |   python memory_cli.py remove <id>"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import memory_store  # noqa: E402

MEMORY_FILE = Path(__file__).resolve().parent.parent / "user_memory.json"


def main(argv) -> int:
    if len(argv) >= 2 and argv[0] == "add":
        i = memory_store.add(MEMORY_FILE, " ".join(argv[1:]))
        print("remembered" if i else "nothing to remember")
        return 0
    if argv[:1] == ["list"]:
        for it in memory_store.load(MEMORY_FILE):
            print(it["id"], it["text"])
        return 0
    if len(argv) == 2 and argv[0] == "remove":
        print("removed" if memory_store.remove(MEMORY_FILE, argv[1]) else "not found")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
