"""
Utilities for working with Amharic (Ethiopic script) text.
"""

ETHIOPIC_START = 0x1200
ETHIOPIC_END = 0x137F
ETHIOPIC_SUPPLEMENT_START = 0x1380
ETHIOPIC_SUPPLEMENT_END = 0x139F

ETHIOPIC_ONES = ["", "፩", "፪", "፫", "፬", "፭", "፮", "፯", "፰", "፱"]
ETHIOPIC_TENS = ["", "፲", "፳", "፴", "፵", "፶", "፷", "፸", "፹", "፺"]
ETHIOPIC_HUNDRED = "፻"
ETHIOPIC_TEN_THOUSAND = "፼"

AMHARIC_WORD_SEP = "\u1361"


def is_ethiopic(char: str) -> bool:
    if not char:
        return False
    code = ord(char)
    return (ETHIOPIC_START <= code <= ETHIOPIC_END) or (
        ETHIOPIC_SUPPLEMENT_START <= code <= ETHIOPIC_SUPPLEMENT_END
    )


def to_ethiopic_numeral(n: int) -> str:
    if n <= 0:
        return ""
    if n < 10:
        return ETHIOPIC_ONES[n]
    if n < 100:
        tens, ones = divmod(n, 10)
        return ETHIOPIC_TENS[tens] + ETHIOPIC_ONES[ones]
    if n < 10000:
        hundreds, remainder = divmod(n, 100)
        prefix = "" if hundreds == 1 else to_ethiopic_numeral(hundreds)
        rest = to_ethiopic_numeral(remainder) if remainder else ""
        return prefix + ETHIOPIC_HUNDRED + rest
    ten_thousands, remainder = divmod(n, 10000)
    prefix = "" if ten_thousands == 1 else to_ethiopic_numeral(ten_thousands)
    rest = to_ethiopic_numeral(remainder) if remainder else ""
    return prefix + ETHIOPIC_TEN_THOUSAND + rest


def normalize_amharic(text: str) -> str:
    """Normalize Amharic text for search."""
    if not text:
        return ""
    text = text.replace(AMHARIC_WORD_SEP, " ")
    for punct in "።፣፤፥፦፧፨":
        text = text.replace(punct, " ")
    text = " ".join(text.split())
    return text.strip().lower()
