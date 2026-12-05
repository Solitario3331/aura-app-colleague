"""One short plain line from a Markdown answer, for the 'work is done' notification."""
import re

_FENCE = re.compile(r"^[ \t]*```.*?(?:^[ \t]*```[^\n]*$|\Z)", re.S | re.M)
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_LINE_MARK = re.compile(r"^[ \t]*(?:#{1,6}[ \t]+|>[ \t]?|[-*+][ \t]+|\d+[.)][ \t]+)", re.M)
_EMPH = re.compile(r"(\*\*|__|\*|_)(?=\S)(.+?)(?<=\S)\1(?!\w)")


def snippet(text, limit=140):
    if not isinstance(text, str):
        return ""
    limit = max(2, int(limit))
    t = _FENCE.sub(" ", text)
    t = _IMAGE.sub(" ", t)
    t = _LINK.sub(r"\1", t)
    t = _LINE_MARK.sub("", t)
    t = t.replace("`", "")
    prev = None
    while prev != t:  # nested markers like ***x***
        prev = t
        t = _EMPH.sub(lambda m: m.group(2) if _word_edge(m) else m.group(0), t)
    t = " ".join(t.split())
    if len(t) <= limit:
        return t
    cut = limit - 1
    space = t.rfind(" ", 0, cut + 1)
    head = t[:space] if space > 0 else t[:cut]
    head = head.rstrip().rstrip(",;:-").rstrip()
    return head + "…"


def _word_edge(m):
    """Only treat markers as emphasis at word edges (keeps snake_case and 2*3)."""
    s, a, b = m.string, m.start(), m.end()
    before = s[a - 1] if a > 0 else " "
    after = s[b] if b < len(s) else " "
    return not before.isalnum() and not after.isalnum()
