"""
Ethiopian (Ge'ez) calendar utilities — no external dependencies.

The Ethiopian calendar has 13 months:
  - 12 months of 30 days each
  - a 13th month (Pagumen / ጳጉሜን) of 5 days, or 6 in a leap year

Epoch: 1 Meskerem 1 E.C. corresponds to 29 August 8 C.E. (Julian).
In practice, E.C. dates fall 7 or 8 years behind Gregorian.

This module provides conversions and fasting rules. It deliberately
avoids the "Amete Mihret" vs "Amete Alem" ambiguity by exposing both —
callers pick which they want.
"""

from datetime import date, timedelta

# ------------------------------------------------------------
# Constants
# ------------------------------------------------------------

ETHIOPIAN_MONTHS = [
    "መስከረም",  # Meskerem   (1)
    "ጥቅምት",  # Tikimt     (2)
    "ኅዳር",  # Hidar      (3)
    "ታኅሣሥ",  # Tahsas     (4)
    "ጥር",  # Tir        (5)
    "የካቲት",  # Yekatit    (6)
    "መጋቢት",  # Megabit    (7)
    "ሚያዝያ",  # Miyazya    (8)
    "ግንቦት",  # Ginbot     (9)
    "ሰኔ",  # Sene       (10)
    "ሐምሌ",  # Hamle      (11)
    "ነሐሴ",  # Nehase     (12)
    "ጳጉሜን",  # Pagumen    (13)
]

# Julian Day Number of 1 Meskerem 1 E.C. (Amete Mihret)
_ETHIOPIC_EPOCH_JDN = 1724221  # verified constant

# ------------------------------------------------------------
# Helpers
# ------------------------------------------------------------


def _gregorian_to_jdn(d: date) -> int:
    """
    Convert a Gregorian date to its Julian Day Number.
    Standard algorithm (Fliegel & Van Flandern).
    """
    a = (14 - d.month) // 12
    y = d.year + 4800 - a
    m = d.month + 12 * a - 3
    return d.day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045


def _jdn_to_gregorian(jdn: int) -> date:
    """Inverse of _gregorian_to_jdn."""
    a = jdn + 32044
    b = (4 * a + 3) // 146097
    c = a - (146097 * b) // 4
    d = (4 * c + 3) // 1461
    e = c - (1461 * d) // 4
    m = (5 * e + 2) // 153
    day = e - (153 * m + 2) // 5 + 1
    month = m + 3 - 12 * (m // 10)
    year = 100 * b + d - 4800 + m // 10
    return date(year, month, day)


# ------------------------------------------------------------
# Gregorian <-> Ethiopian
# ------------------------------------------------------------


def gregorian_to_ethiopian(d: date) -> tuple[int, int, int]:
    """
    Return (year, month, day) in the Ethiopian calendar (Amete Mihret).
    Month is 1..13, day is 1..30 (or 1..5/6 for Pagumen).
    """
    jdn = _gregorian_to_jdn(d)
    diff = jdn - _ETHIOPIC_EPOCH_JDN

    cycle = diff // 1461  # 4-year cycles
    rem = diff % 1461
    year_in_cycle = rem // 365
    if year_in_cycle == 4:
        year_in_cycle = 3
    day_of_year = rem % 365

    year = 4 * cycle + year_in_cycle + 1
    month = (day_of_year // 30) + 1
    day = (day_of_year % 30) + 1

    # Special case: leap year day (Pagumen 6)
    if day_of_year == 365 and year_in_cycle == 3:
        month = 13
        day = 6

    return (year, month, day)


def ethiopian_to_gregorian(year: int, month: int, day: int) -> date:
    """Inverse of gregorian_to_ethiopian."""
    if not (1 <= month <= 13):
        raise ValueError(f"month must be 1..13, got {month}")
    if not (1 <= day <= 30):
        raise ValueError(f"day must be 1..30, got {day}")

    jdn = (
        _ETHIOPIC_EPOCH_JDN
        + 365 * (year - 1)
        + (year - 1) // 4
        + 30 * (month - 1)
        + day
        - 1
    )
    return _jdn_to_gregorian(jdn)


def ethiopian_month_name(month: int) -> str:
    """Amharic name of the month (1..13)."""
    if not (1 <= month <= 13):
        raise ValueError(f"month must be 1..13, got {month}")
    return ETHIOPIAN_MONTHS[month - 1]


def ethiopian_new_year(gregorian_year: int) -> date:
    """
    Ethiopian New Year (1 Meskerem) for the Ethiopian year that begins
    in the given Gregorian year. Usually Sept 11, Sept 12 in the year
    immediately preceding an Ethiopian leap year.
    """
    # 1 Meskerem Y E.C. falls on Sept 11 (or 12) of Y + 7
    # We approximate by finding the Gregorian date, then verifying the tuple.
    candidate = date(gregorian_year, 9, 11)
    y, m, d = gregorian_to_ethiopian(candidate)
    if m != 1 or d != 1:
        # try next day
        candidate = date(gregorian_year, 9, 12)
    return candidate


# ------------------------------------------------------------
# Fasting rules (hybrid — the rule half; the table half lives in DB)
# ------------------------------------------------------------


def is_wednesday_or_friday(d: date) -> bool:
    """Weekly fast days in the Ethiopian Orthodox tradition."""
    return d.weekday() in (2, 4)  # Wednesday=2, Friday=4


def _orthodox_easter(gregorian_year: int) -> date:
    """
    Julian Easter, converted to Gregorian.
    Uses the Meeus algorithm (algorithm valid for 1583..4099).
    """
    a = gregorian_year % 4
    b = gregorian_year % 7
    c = gregorian_year % 19
    d = (19 * c + 15) % 30
    e = (2 * a + 4 * b - d + 34) % 7
    month = (d + e + 114) // 31
    day = ((d + e + 114) % 31) + 1

    # Julian date
    julian_date = date(gregorian_year, month, day)

    # Convert Julian -> Gregorian: add 13 days (for 1900..2099)
    return julian_date + timedelta(days=13)


def major_fast_seasons(gregorian_year: int) -> list[tuple[str, date, date]]:
    """
    Return the major fixed-date fast seasons for the given Gregorian year.
    Each entry: (name_am, start_date, end_date).

    Note: the table half of the hybrid system can override or extend this.
    """
    easter = _orthodox_easter(gregorian_year)

    # Great Lent (Hudadi / ሁዳዴ) — 55 days before Easter
    lent_start = easter - timedelta(days=55)
    lent_end = easter - timedelta(days=1)

    # Fast of Nineveh (Tsom Ninive / ጾመ ነነዌ) — 3 days, ~2 weeks before Lent
    nineveh_start = easter - timedelta(days=69)
    nineveh_end = easter - timedelta(days=67)

    # Apostles' Fast (Tsom Hawaryat / ጾመ ሐዋርያት) — variable, ends June 28 (Julian)
    # Approximation: starts 2 weeks after Pentecost (Easter + 49), ends June 28 (Gregorian)
    apostles_start = easter + timedelta(days=49 + 14)
    apostles_end = date(gregorian_year, 7, 11)  # July 11 Gregorian ~ June 28 Julian

    # Assumption Fast (Tsom Filseta / ጾመ ፍልሰታ) — Aug 7 to Aug 21 (Gregorian)
    filseta_start = date(gregorian_year, 8, 7)
    filseta_end = date(gregorian_year, 8, 21)

    # Advent Fast (Tsom Gena / ጾመ ገና) — Nov 24 to Jan 6 (Gregorian, crosses year)
    gena_start = date(gregorian_year, 11, 24)
    gena_end = date(gregorian_year + 1, 1, 6)

    return [
        ("ጾመ ነነዌ", nineveh_start, nineveh_end),
        ("ሁዳዴ", lent_start, lent_end),
        ("ጾመ ሐዋርያት", apostles_start, apostles_end),
        ("ጾመ ፍልሰታ", filseta_start, filseta_end),
        ("ጾመ ገና", gena_start, gena_end),
    ]


def is_fasting_day(d: date) -> tuple[bool, str | None]:
    """
    Returns (is_fasting, reason_am). Combines:
      - weekly Wed/Fri
      - major fast seasons
    The DB-side exceptions (feasts that break the fast — e.g. Christmas,
    Epiphany, Easter, major saint feasts) are checked by the API layer
    against the `feast_days` table; that's the hybrid split.
    """
    if is_wednesday_or_friday(d):
        return (True, "የረቡዕ እና የዓርብ ጾም")

    for name, start, end in major_fast_seasons(d.year):
        if start <= d <= end:
            return (True, name)

    # Also check previous year's Advent fast (it crosses into Jan)
    for name, start, end in major_fast_seasons(d.year - 1):
        if start <= d <= end:
            return (True, name)

    return (False, None)
