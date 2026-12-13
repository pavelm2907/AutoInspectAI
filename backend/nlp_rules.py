"""Local rule-based NLP for English auction reports (UK side conventions).
No inference of hidden faults, repair prices or unstated damage severity.
"""

import re
from dataclasses import dataclass

# Longest / specialised expressions first. Front/rear/side belong to the clause.
ALIASES = [
    ("back-windshield", r"(?:rear|back)\s+(?:windscreen|windshield|screen|glass)"),
    ("windshield", r"(?:front\s+)?(?:windscreen|windshield)"),
    (
        "headlight",
        r"(?:front\s+)?(?:head\s*(?:lights?|lamps?))|front\s+(?:lights?|lamps?)",
    ),
    ("tail-light", r"(?:tail\s*(?:lights?|lamps?)|rear\s+(?:lights?|lamps?))"),
    ("mirror", r"(?:wing|door|side)\s+mirrors?|mirrors?"),
    ("quarter-panel", r"(?:rear|back)\s+(?:wings?|fenders?)|quarter[ -]panels?"),
    ("fender", r"(?:front\s+)?(?:wings?|fenders?)"),
    ("front-bumper", r"front\s+bumpers?"),
    ("back-bumper", r"(?:rear|back)\s+bumpers?"),
    ("bumper", r"bumpers?"),
    ("front-window", r"front\s+(?:side\s+)?(?:windows?|door\s+glass)"),
    ("back-window", r"(?:rear|back)\s+(?:side\s+windows?|side\s+glass|door\s+glass)"),
    ("window", r"(?:side\s+)?windows?|door\s+glass"),
    ("front-door", r"front\s+doors?"),
    ("back-door", r"(?:rear|back)\s+doors?"),
    ("door", r"doors?"),
    ("hood", r"bonnet|hood"),
    ("trunk", r"boot(?:\s+lid)?|trunk(?:\s+lid)?|tailgate"),
    ("rocker-panel", r"sills?|rocker[ -]panels?"),
    ("roof", r"roof"),
    ("grille", r"grill(?:e)?"),
    ("license-plate", r"(?:number|licen[cs]e)[ -]plates?"),
    ("front-wheel", r"front\s+wheels?"),
    ("back-wheel", r"(?:rear|back)\s+wheels?"),
    ("wheel", r"wheels?"),
    ("ac-radiator", r"(?:a/c|ac|air[ -]?con(?:ditioning)?)\s+(?:radiator|condenser)"),
    ("radiator", r"(?:coolant\s+|cooling\s+)?radiator"),
    ("cooling-system", r"cooling\s+system|coolant(?!\s+radiator)"),
    ("engine", r"engine|motor"),
    ("gearbox", r"gearbox|transmission"),
    ("suspension", r"suspension|shock\s+absorbers?"),
    ("airbag", r"air\s*bags?|srs"),
    ("chassis", r"chassis|frame|structural\s+damage"),
    ("brakes", r"brakes?|braking\s+system"),
    ("steering", r"steering(?:\s+rack)?"),
]
PART_RE = re.compile(
    r"\b(?:"
    + "|".join("(?P<p%d>%s)" % (i, p) for i, (_, p) in enumerate(ALIASES))
    + r")\b",
    re.I,
)
LEFT = r"\b(?:left|near\s*side|ns[fr]?|n\s*/\s*s(?:\s*/\s*[fr])?)\b"
RIGHT = r"\b(?:right|off\s*side|os[fr]?|o\s*/\s*s(?:\s*/\s*[fr])?)\b"
NEG = r"\b(?:no|not|without|undamaged|intact|unaffected|no signs of)\b"
UNCERTAIN = r"\b(?:possible|possibly|suspected|suspect|may|might|could|appears?|unconfirmed|unknown|not checked|not tested|needs checking|to be confirmed)\b|\?"
REPLACE = r"\b(?:(?:needs?|requires?|requiring)\s+(?:a\s+)?(?:new|replac\w*)|(?:needs?|requires?)\s+to\s+be\s+replaced|replacement\s+(?:needed|required)|to\s+be\s+replaced|beyond\s+(?:economical\s+)?repair|missing|absent)\b"
ISSUES = {
    "dent": r"\b(?:dent\w*|dint\w*)\b",
    "scratch": r"\b(?:scratch\w*|scuff\w*|scrap(?:e|ed|es|ing))\b",
    "crack": r"\b(?:crack\w*|split\w*)\b",
    "broken": r"\b(?:broken|shatter\w*|smash\w*)\b",
    "deformed": r"\b(?:bent|buckled|crushed|deform\w*)\b",
    "leak": r"\b(?:leak\w*|losing\s+coolant)\b",
    "deployed": r"\b(?:deploy\w*|fired|activated)\b",
    "not-running": r"\b(?:does\s+not|doesn['’]t|will\s+not|won['’]t|fails?\s+to)\s+(?:start|run)\b|\bnon[- ]?runner\b|\bnot\s+(?:starting|running)\b",
    "damaged": r"\b(?:damage[ds]?|fault\w*|defective|failed|seized)\b",
}
POSITIVE = r"\b(?:starts?|runs?|running|working|operational|intact|undamaged)\b"


@dataclass(frozen=True)
class Finding:
    part: str | None
    side: str | None
    kinds: tuple[str, ...]
    status: str  # damage, uncertain, negative, information
    action: str | None
    evidence: str


def clauses(text):
    for sentence in re.split(r"[,;\n]+|(?<=[.!?])\s+|\s+[–—]\s+", text or ""):
        buffer = []
        # Split conjunctions only when the following segment mentions a part.
        chunks = re.split(r"(\s+(?:and|but|however)\s+)", sentence, flags=re.I)
        for i in range(0, len(chunks), 2):
            piece = chunks[i].strip(" .!")
            if not piece:
                continue
            if (
                not PART_RE.search(piece)
                and buffer
                and not re.search(r"\b(?:tyres?|tires?)\b", piece, re.I)
            ):
                buffer[-1] += chunks[i - 1] + piece
            else:
                buffer.append(piece)
        yield from buffer
        buffer = []


def analyze(text):
    result = []
    for clause in clauses(text):
        matches = list(PART_RE.finditer(clause))
        if len(matches) == 2 and any(
            ALIASES[int(m.lastgroup[1:])][0] == "radiator" for m in matches
        ):
            matches = [m for m in matches if m.group().casefold() != "coolant"]
        if not matches and re.search(r"\b(?:tyres?|tires?)\b", clause, re.I):
            continue
        # More than one entity without clause boundaries: preserve as review,
        # rather than attaching all adjectives to every component.
        if len(matches) > 1:
            result.append(Finding(None, None, (), "uncertain", None, clause))
            continue
        part = ALIASES[int(matches[0].lastgroup[1:])][0] if matches else None
        left = bool(re.search(LEFT, clause, re.I))
        right = bool(re.search(RIGHT, clause, re.I))
        side = "left" if left and not right else "right" if right and not left else None
        if part == "fender" and re.search(
            r"\b(?:rear|back|nsr|osr|[no]/s/r)\b", clause, re.I
        ):
            part = "quarter-panel"
        if part in {"door", "bumper", "window", "wheel"}:
            front = bool(re.search(r"\b(?:front|nsf|osf|[no]/s/f)\b", clause, re.I))
            rear = bool(re.search(r"\b(?:rear|back|nsr|osr|[no]/s/r)\b", clause, re.I))
            if front != rear:
                part = ("front-" if front else "back-") + part
        kinds = {k for k, p in ISSUES.items() if re.search(p, clause, re.I)}
        replace = bool(re.search(REPLACE, clause, re.I))
        # Negated operational status is itself a fault; no-start must not be discarded.
        not_running = "not-running" in kinds
        negative = bool(re.search(NEG, clause, re.I)) and not not_running
        if "broken" in kinds:
            if part in {
                "windshield",
                "back-windshield",
                "window",
                "front-window",
                "back-window",
            }:
                kinds.remove("broken")
                kinds.add("glass shatter")
            elif part in {"headlight", "tail-light"}:
                kinds.remove("broken")
                kinds.add("lamp broken")
        # Component-level wording must not turn a broken hinge into a whole-panel replacement.
        component = bool(
            re.search(
                r"\b(?:hinges?|locks?|latches?|handles?|mounts?|mountings?|brackets?|bulbs?|wipers?|regulators?|washers?)\b",
                clause,
                re.I,
            )
        )
        if (
            component
            or re.search(UNCERTAIN, clause, re.I)
            or (left and right)
            or (
                negative
                and (replace or re.search(r"\b(?:but|however)\b", clause, re.I))
            )
        ):
            status = "uncertain"
        elif negative:
            status = "negative"
        elif kinds or replace:
            status = "damage" if part else "uncertain"
        elif re.search(POSITIVE, clause, re.I):
            status = "information"
        else:
            status = "uncertain"
        result.append(
            Finding(
                part,
                side,
                tuple(sorted(kinds)),
                status,
                "replace" if replace and status == "damage" else None,
                clause,
            )
        )
    return result
