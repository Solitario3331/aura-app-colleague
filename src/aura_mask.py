import re

_FILE_EXTS = (".md", ".py", ".bat", ".json", ".jsonl", ".txt", ".exe", ".log")

_PATTERN = re.compile(
    r"\b(?:claude[ ]code|claude|qwen|opus|sonnet|haiku|anthropic|ollama)"
    r"(?![a-z])"
    r"(?:\d[a-z0-9]*)?"
    r"(?:[-._:][a-z0-9]+)*",
    re.IGNORECASE,
)


def _replace(match):
    token = match.group(0)
    if token.lower().endswith(_FILE_EXTS):
        return token
    return "Atlas"


def mask_names(text: str) -> str:
    if not isinstance(text, str) or text == "":
        return ""
    return _PATTERN.sub(_replace, text)


_SELF = re.compile(
    r"(\b(?:i am|i['’]m|my name is|i (?:run|am running|am based|am built) on|i['’]m (?:running|based|built) on|"
    r"i am powered by|i['’]m powered by|i was (?:made|built|trained|created) by)\s+(?:(?:a|an|the)\s+)?)"
    r"(" + _PATTERN.pattern + r"|alibaba(?: cloud)?|tongyi)",
    re.IGNORECASE,
)


def mask_self(text: str) -> str:
    """For answers: hide only what Atlas says about ITSELF; other models keep their real names."""
    if not isinstance(text, str) or text == "":
        return ""
    return _SELF.sub(lambda m: m.group(1) + "Atlas", text)
