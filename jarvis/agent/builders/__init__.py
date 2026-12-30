"""File builders for prepared work: PowerPoint, Word, Excel, and PDF text."""
import re


def plain(v):
    """An AI's value as text that can go in a file (Office files refuse control characters)."""
    if isinstance(v, dict):
        v = v.get("text") or v.get("point") or next((x for x in v.values() if isinstance(x, str)), "")
    elif isinstance(v, (list, tuple)):
        v = " ".join(plain(x) for x in v)
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", "", "" if v is None else str(v)).strip()


def texts(v):
    """A list of texts, however the AI wrote it: null, one string with a line per point, or a proper list."""
    if isinstance(v, str):
        v = [re.sub(r"^\s*[-*•]\s+", "", line) for line in v.split("\n")]
    elif not isinstance(v, (list, tuple)):
        v = [] if v is None or isinstance(v, (bool, dict)) and not v else [v]
    return [t for t in map(plain, v) if t]


def rows(v, columns=()):
    """Table rows as lists: each may come as a list, an object keyed by column, or a single value."""
    out = []
    for r in v if isinstance(v, (list, tuple)) else []:
        if isinstance(r, dict):
            r = [r.get(c, "") for c in columns] if any(c in r for c in columns) else list(r.values())
        elif r is None:
            continue
        elif not isinstance(r, (list, tuple)):
            r = [r]
        out.append([c if isinstance(c, (int, float)) else plain(c) for c in r])
    return out
