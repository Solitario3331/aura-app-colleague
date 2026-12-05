"""Schedule tasks/reminders for the Atlas app (runs while Atlas is open).
  python schedule_cli.py add [--remind] [--atlas] (--in MIN | --at "YYYY-MM-DD HH:MM" | --at HH:MM |
                              --daily HH:MM | --weekly DAY HH:MM | --every MIN) "what to do"
  python schedule_cli.py list   |   python schedule_cli.py remove <id>
--remind = only show a reminder (nothing runs). --atlas = run with Atlas (Claude) instead of the free local helper.
DAY = monday..sunday. --at HH:MM = the next time it is HH:MM (today or tomorrow)."""
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_logic  # noqa: E402
import schedule_store  # noqa: E402

FILE = Path(__file__).resolve().parent.parent / "schedules.json"
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _when(args):
    """Pops the schedule flags from args; returns (when, rest) or (None, msg)."""
    act, mode, when, rest, i = "task", "local", None, [], 0
    while i < len(args):
        a = args[i]
        try:
            if a == "--remind":
                act = "remind"
            elif a == "--atlas":
                mode = "claude"
            elif a == "--in":
                when = {"kind": "once", "at": time.time() + float(args[i + 1]) * 60}
                i += 1
            elif a == "--at":
                v = args[i + 1]
                i += 1
                hm = schedule_logic.parse_time(v)
                if hm:
                    now = datetime.now()
                    t = now.replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
                    if t <= now:
                        t += timedelta(days=1)
                else:
                    t = datetime.strptime(v.strip(), "%Y-%m-%d %H:%M")
                when = {"kind": "once", "at": t.timestamp()}
            elif a == "--daily":
                when = {"kind": "daily", "time": args[i + 1]}
                i += 1
            elif a == "--weekly":
                when = {"kind": "weekly", "day": DAYS.index(args[i + 1].lower()), "time": args[i + 2]}
                i += 2
            elif a == "--every":
                when = {"kind": "every", "minutes": int(args[i + 1])}
                i += 1
            else:
                rest.append(a)
        except (IndexError, ValueError):
            return None, "bad value after " + a
        i += 1
    return (when, act, mode), " ".join(rest)


def main(argv) -> int:
    if argv[:1] == ["add"]:
        parsed, text = _when(argv[1:])
        if not parsed or not parsed[0]:
            print("ERROR: " + (text if not parsed else "say when (--in / --at / --daily / --weekly / --every)"))
            return 1
        when, act, mode = parsed
        if not schedule_logic.is_valid(when):
            print("ERROR: that time is not valid")
            return 1
        i = schedule_store.add(FILE, text, when, act, mode)
        print(("scheduled: " + schedule_logic.describe(when) + " (id " + i + ")") if i else "ERROR: nothing to schedule")
        return 0 if i else 1
    if argv[:1] == ["list"]:
        for it in schedule_store.load(FILE):
            print(it["id"], "on" if it.get("on") else "off", schedule_logic.describe(it.get("when")), "-", it.get("text"))
        return 0
    if len(argv) == 2 and argv[0] == "remove":
        print("removed" if schedule_store.remove(FILE, argv[1]) else "not found")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
