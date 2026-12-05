from datetime import datetime, timedelta


def parse_time(text):
    if not isinstance(text, str):
        return None
    text = text.strip()
    if ':' not in text:
        return None
    parts = text.split(':')
    if len(parts) != 2:
        return None
    h_str, m_str = parts
    if len(m_str) != 2:
        return None
    if len(h_str) not in (1, 2):
        return None
    if not h_str.isdigit() or not m_str.isdigit():
        return None
    h = int(h_str)
    m = int(m_str)
    if h < 0 or h > 23:
        return None
    if m < 0 or m > 59:
        return None
    return (h, m)


def is_valid(when):
    if not isinstance(when, dict):
        return False
    kind = when.get('kind')
    if kind == 'once':
        if 'at' not in when:
            return False
        at = when['at']
        if isinstance(at, bool):
            return False
        if not isinstance(at, (int, float)):
            return False
        return True
    elif kind == 'every':
        if 'minutes' not in when:
            return False
        minutes = when['minutes']
        if isinstance(minutes, bool):
            return False
        if not isinstance(minutes, int):
            return False
        if minutes < 1:
            return False
        return True
    elif kind == 'daily':
        if 'time' not in when:
            return False
        return parse_time(when['time']) is not None
    elif kind == 'weekly':
        if 'day' not in when or 'time' not in when:
            return False
        day = when['day']
        if isinstance(day, bool):
            return False
        if not isinstance(day, int):
            return False
        if day < 0 or day > 6:
            return False
        return parse_time(when['time']) is not None
    return False


def is_due(when, last, now):
    if not is_valid(when):
        return False
    kind = when['kind']
    if kind == 'once':
        at = when['at']
        return now >= at and last < at
    elif kind == 'every':
        minutes = when['minutes']
        return now - last >= minutes * 60
    elif kind == 'daily':
        hm = parse_time(when['time'])
        if hm is None:
            return False
        h, m = hm
        now_dt = datetime.fromtimestamp(now)
        t = now_dt.replace(hour=h, minute=m, second=0, microsecond=0)
        if t > now_dt:
            t = t - timedelta(days=1)
        t_ts = t.timestamp()
        return last < t_ts
    elif kind == 'weekly':
        hm = parse_time(when['time'])
        if hm is None:
            return False
        h, m = hm
        day = when['day']
        now_dt = datetime.fromtimestamp(now)
        # now_dt.weekday() returns 0=Monday..6=Sunday
        today_weekday = now_dt.weekday()
        # Find the most recent moment <= now that is weekday `day` at HH:MM
        # Start with today
        t = now_dt.replace(hour=h, minute=m, second=0, microsecond=0)
        # If today's weekday is not `day`, we need to go back
        # Calculate days back: (today_weekday - day) % 7
        days_back = (today_weekday - day) % 7
        t = t - timedelta(days=days_back)
        # If t > now, go back another week
        if t > now_dt:
            t = t - timedelta(days=7)
        t_ts = t.timestamp()
        return last < t_ts
    return False


def describe(when):
    if not is_valid(when):
        return "Invalid schedule"
    kind = when['kind']
    if kind == 'once':
        at = when['at']
        dt = datetime.fromtimestamp(at)
        return "Once on {} at {:02d}:{:02d}".format(dt.strftime('%Y-%m-%d'), dt.hour, dt.minute)
    elif kind == 'every':
        minutes = when['minutes']
        if minutes == 1:
            return "Every minute"
        if minutes % 60 == 0:
            hours = minutes // 60
            if hours == 1:
                return "Every hour"
            else:
                return "Every {} hours".format(hours)
        return "Every {} minutes".format(minutes)
    elif kind == 'daily':
        hm = parse_time(when['time'])
        h, m = hm
        return "Every day at {:02d}:{:02d}".format(h, m)
    elif kind == 'weekly':
        hm = parse_time(when['time'])
        h, m = hm
        day = when['day']
        day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        return "Every {} at {:02d}:{:02d}".format(day_names[day], h, m)
    return "Invalid schedule"
