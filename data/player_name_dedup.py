"""Merge spelling variants of the same player across Cricbuzz data sources.

Different Cricbuzz surfaces name the same player differently — the scorecard
API uses initials-form ("J Denly", "CJ Anderson") while commentary and squad
pages use full names ("Joe Denly", "Corey Anderson"), and long-form names
drop middle words ("Thomas Stewart Rogers" vs "Tom Rogers"). Any union
across sources without variant merging double-counts players: confirmed
real in outcomes.json — XIs of 12-14 "players" (J Denly + Joe Denly,
M Milnes + Matt Milnes, CJ Anderson + Corey Anderson), and unions passing
an ">= 11 players" completeness gate while really holding 8-9 people.
"""
from __future__ import annotations

# Common English short-form ↔ formal first names seen in team sheets.
# Only pairs where the short form is NOT a prefix of the formal one
# (prefix pairs like Matt/Matthew are handled structurally below).
_NICKNAMES = {
    "tom": "thomas", "bill": "william", "bob": "robert",
    "jim": "james", "jimmy": "james", "jack": "john",
    "harry": "henry", "ted": "edward", "dick": "richard",
}


def _first_tokens_compatible(a: str, b: str) -> bool:
    """Could `a` and `b` be the same first name / initials?"""
    if a == b:
        return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    # "matt" / "matthew", "j" / "joe" — genuine short forms are prefixes
    if long_.startswith(short):
        return True
    # Pure initials ("cj" for Corey James): 1-2 chars, first letters match
    if len(short) <= 2 and short[0] == long_[0]:
        return True
    # Known nickname pairs ("tom" / "thomas")
    if _NICKNAMES.get(short) == long_ or _NICKNAMES.get(long_) == short:
        return True
    return False


def same_player(name_a: str, name_b: str) -> bool:
    """True if two scraped names plausibly refer to the same player.

    Deliberately conservative: requires an identical surname, plus a first
    token that is a prefix / initials / known short form of the other.
    Distinct teammates sharing a surname ("Sam Curran" vs "Tom Curran")
    do NOT match — their first tokens fail every compatibility rule.
    """
    a = (name_a or "").replace("-", " ").lower().strip()
    b = (name_b or "").replace("-", " ").lower().strip()
    if not a or not b:
        return False
    if a == b:
        return True
    ta, tb = a.split(), b.split()
    # One name is a word-suffix of the other: "Redmayne" / "Georgia Redmayne"
    if a.endswith(" " + b) or b.endswith(" " + a):
        return True
    if ta[-1] != tb[-1]:
        # Abbreviated surname: "Ashwin Ram B" vs "Ashwin Ram Burgubavi" —
        # identical leading tokens, and one last token is a single-letter
        # initial of the other. Anything less exact stays two people.
        la, lb = ta[-1], tb[-1]
        return (len(ta) == len(tb) >= 2
                and ta[:-1] == tb[:-1]
                and ((len(la) == 1 and lb.startswith(la))
                     or (len(lb) == 1 and la.startswith(lb))))
    if ta[0] == tb[0]:
        # Same first + last token, different length = dropped middle name
        # ("Niamh Holland" / "Niamh Fiona Holland"). Same length would mean
        # two DIFFERENT middle tokens — two distinct people.
        return len(ta) != len(tb)
    return _first_tokens_compatible(ta[0], tb[0])


def dedupe_players(names: list) -> list:
    """Collapse variant spellings, keeping the longest (most complete) form.

    Order-preserving with respect to first appearance of each player.
    """
    kept: list[str] = []
    for name in names:
        if not name:
            continue
        for i, existing in enumerate(kept):
            if same_player(existing, name):
                if len(name) > len(existing):
                    kept[i] = name
                break
        else:
            kept.append(name)
    return kept
