"""
Parse verse references like "1", "1-5", "1,3,5", "1-3,7,10" into int lists.
"""


def parse_verse_spec(spec: str, max_verse: int | None = None) -> list[int]:
    """
    "1"        -> [1]
    "1-5"      -> [1,2,3,4,5]
    "1,3,5"    -> [1,3,5]
    "1-3,7,10" -> [1,2,3,7,10]
    """
    if not spec:
        return []

    out: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            start, end = int(a), int(b)
            if end < start:
                start, end = end, start
            for n in range(start, end + 1):
                if max_verse is None or n <= max_verse:
                    out.add(n)
        else:
            n = int(part)
            if max_verse is None or n <= max_verse:
                out.add(n)
    return sorted(out)
