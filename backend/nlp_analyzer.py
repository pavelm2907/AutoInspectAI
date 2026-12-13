"""Hybrid NLP: local NER, bilingual normalization and conservative linking."""

import re
from dataclasses import asdict
from nlp_rules import (
    Finding,
    analyze as rules_analyze,
    clauses,
    PART_RE,
    ALIASES,
    LEFT,
    RIGHT,
    ISSUES,
)
from nlp_runtime import infer

# Canonical part codes match repair_advisor.py and the existing YOLO model.
RU_PARTS = [
    ("windshield", r"лобов\w*\s+ст[её]кл\w*|лобовух\w*"),
    ("back-windshield", r"задн\w*\s+ст[её]кл\w*"),
    ("window", r"боков\w*\s+ст[её]кл\w*|стекл\w*"),
    ("mirror", r"зеркал\w*"),
    ("hood", r"капот\w*"),
    ("bumper", r"бампер\w*"),
    ("quarter-panel", r"задн\w*\s+крыл\w*"),
    ("fender", r"крыл\w*"),
    ("door", r"двер\w*"),
    ("headlight", r"фар\w*"),
    ("tail-light", r"фонар\w*"),
    ("wheel", r"кол[её]сн\w*\s+диск\w*|диск\w*|кол[её]с\w*"),
    ("trunk", r"крышк\w*\s+багажник\w*|багажник\w*"),
    ("roof", r"крыш[ауеи]\b|крыш\w*"),
    ("rocker-panel", r"порог\w*"),
    ("grille", r"реш[её]тк\w*\s+радиатор\w*"),
    ("engine", r"двигател\w*|мотор\w*"),
    ("gearbox", r"кпп|акпп|коробк\w*"),
    ("clutch", r"сцеплен\w*"),
    ("suspension", r"подвеск\w*|амортизатор\w*"),
    ("radiator", r"радиатор\w*"),
    ("airbag", r"подушк\w*\s+безопасност\w*"),
    ("brakes", r"тормоз\w*"),
    ("steering", r"рулев\w*\s+рейк\w*"),
]
EXTRA_EN = [
    ("quarter-panel", r"rear\s+quarter(?:\s+panel)?s?"),
    ("clutch", r"clutch"),
    ("wheel", r"alloy\s+wheels?|wheel\s+rims?|rims?"),
]
EXTRA_RE = re.compile(
    r"(?<!\w)(?:"
    + "|".join(f"(?P<x{i}>{p})" for i, (_, p) in enumerate(EXTRA_EN + RU_PARTS))
    + r")(?!\w)",
    re.I,
)
MORE_ISSUES = {
    "scratch": r"curb\s*rash|kerb\s*rash|paint\s+chips?|царап\w*|пот[её]рт\w*|задир\w*|скол\w*",
    "dent": r"вмят\w*|мят\w*|помят\w*",
    "crack": r"трещ\w*|тресн\w*",
    "broken": r"разбит\w*|слом\w*|разруш\w*",
    "deformed": r"деформ\w*|погнут\w*",
    "damaged": r"поврежд\w*|неисправ\w*",
    "corrosion": r"corrosion|rust\w*|ржав\w*|коррози\w*|гнил\w*|рыжик\w*",
    "leak": r"теч[ьиёт]\w*|утеч\w*",
    "deployed": r"сработал\w*",
    "not-running": r"не\s+завод\w*|не\s+запуска\w*",
    "wear": r"wear\s+and\s+tear|износ\w*",
}
NEGATIVE = re.compile(
    r"\b(?:no|not|without|undamaged|intact|без|нет|отсутствуют|цел\w*|не\s+поврежд\w*)\b",
    re.I,
)
HISTORY = re.compile(
    r"\b(?:previously|prior|formerly|was\s+(?:repaired|replaced|painted)|had\s+been\s+repaired|(?:replaced|repaired|painted)\s+(?:last|in|\d+\s+years?\s+ago)|ранее|в\s+прошлом|прошл\w*|замен[её]н\w*|отремонтирован\w*|покрашен\w*)\b",
    re.I,
)
UNCERTAIN = re.compile(
    r"\b(?:possible|possibly|suspected|may|might|could|возможно|вероятно|подозрение|не\s+провер\w*|требует\s+проверки)\b|\?",
    re.I,
)
REPLACEMENT = re.compile(
    r"\b(?:под\s+замену|требуется\s+замена|нужна\s+замена|необходимо\s+заменить|needs?\s+(?:a\s+)?replacement|requires?\s+replacement)\b",
    re.I,
)
FRONT = r"\b(?:front|lf|rf|nsf|osf|передн\w*)\b|\b[no]\s*/\s*s\s*/\s*f\b"
REAR = r"\b(?:rear|back|lr|rr|nsr|osr|задн\w*)\b|\b[no]\s*/\s*s\s*/\s*r\b"
SIZE = re.compile(
    r'(?<![\w.])(?P<op>[<>≤≥]?)[ \t]*(?P<a>\d+(?:[.,]\d+)?)(?:\s*(?:to|[-–—]|до)\s*(?P<b>\d+(?:[.,]\d+)?))?\s*(?P<unit>inches|inch|in\b|[″"]|см\b|cm\b|мм\b|mm\b|дюйм\w*)',
    re.I,
)


def sizes(text):
    out = []
    for m in SIZE.finditer(text):
        unit = m["unit"].lower()
        factor = 0.1 if unit in ("мм", "mm") else 1 if unit in ("см", "cm") else 2.54
        a = float(m["a"].replace(",", "."))
        b = float(m["b"].replace(",", ".")) if m["b"] else None
        if b is not None and b < a:
            continue
        op = m["op"] or None
        if op and b is not None:
            continue
        out.append(
            {
                "text": m.group().strip(),
                "operator": op,
                "min_cm": None if op in ("<", "≤") else round(a * factor, 2),
                "max_cm": (
                    None
                    if op in (">", "≥")
                    else round((b if b is not None else a) * factor, 2)
                ),
            }
        )
    return out


def part_matches(text):
    found = []
    for m in PART_RE.finditer(text):
        found.append((m.start(), m.end(), ALIASES[int(m.lastgroup[1:])][0]))
    for m in EXTRA_RE.finditer(text):
        found.append(
            (m.start(), m.end(), (EXTRA_EN + RU_PARTS)[int(m.lastgroup[1:])][0])
        )
    selected = []
    for x in sorted(found, key=lambda v: (-(v[1] - v[0]), v[0])):
        if not any(x[0] < y[1] and x[1] > y[0] for y in selected):
            selected.append(x)
    return sorted(selected)


def position(part, text):
    left = bool(re.search(LEFT + r"|\b(?:lf|lr|лев\w*)\b", text, re.I))
    right = bool(re.search(RIGHT + r"|\b(?:rf|rr|прав\w*)\b", text, re.I))
    front = bool(re.search(FRONT, text, re.I))
    rear = bool(re.search(REAR, text, re.I))
    side = "left" if left and not right else "right" if right and not left else None
    if part == "fender" and rear and not front:
        part = "quarter-panel"
    if part in {"door", "bumper", "window", "wheel"} and front != rear:
        part = ("front-" if front else "back-") + part
    return part, side, left and right or front and rear


def is_header(text):
    return bool(
        re.fullmatch(r"\s*(?:передний|задний)\s+(?:левый|правый)\s*", text, re.I)
    )


def analyze_report(text):
    text = text or ""
    runtime = infer(text)
    entities = runtime["entities"]
    findings = []
    details = []
    # Existing clause splitter handles English conjunctions; use exact offsets
    # for the corresponding NER entities rather than fuzzy substring matching.
    cursor = 0
    for raw_clause in clauses(re.sub(r"(?<=\d),(?=\d)", "\ue000", text)):
        clause = raw_clause.replace("\ue000", ",")
        start = text.find(clause, cursor)
        if start < 0:
            start = text.find(clause)
        end = start + len(clause) if start >= 0 else -1
        if start >= 0:
            cursor = end
        es = [
            e
            for e in entities
            if start >= 0
            and e["start"] >= start
            and e["end"] <= end
            and e["confidence"] >= 0.70
        ]
        if is_header(clause):
            continue
        if not part_matches(clause) and re.search(
            r"\b(?:tyres?|tires?|шины?|покрышки?)\b", clause, re.I
        ):
            continue
        parts = part_matches(clause)
        # NER contributes candidate part spans; a canonical alias must still
        # map them to our catalogue. Unknown PART stays for human review.
        for e in es:
            if e["label"] != "PART":
                continue
            for a, b, part in part_matches(e["text"]):
                x = (e["start"] - start + a, e["start"] - start + b, part)
                if not any(x[0] < y[1] and x[1] > y[0] for y in parts):
                    parts.append(x)
        old = rules_analyze(clause)
        base = old[0] if len(old) == 1 else None
        kinds = {k for k, p in (ISSUES | {}).items() if re.search(p, clause, re.I)}
        kinds.update(
            k
            for k, p in MORE_ISSUES.items()
            if re.search(r"\b(?:" + p + r")\b", clause, re.I)
        )
        # Neural-only damage expressions are reviewable, not an invented class.
        neural_damage = any(e["label"] == "DAMAGE" for e in es)
        # Context-dependent expressions: trust a neural DAMAGE span only when
        # it also matches an interpretable damage synonym. Novel expressions
        # remain unknown rather than being mapped to an arbitrary repair.
        for e in es:
            if e["label"] == "DAMAGE":
                for kind, pattern in {
                    "scratch": r"\b(?:goug\w*|scored|rashed|chipped|облез\w*)\b",
                    "corrosion": r"\b(?:pitted|oxidized|окисл\w*)\b",
                }.items():
                    if re.search(pattern, e["text"], re.I):
                        kinds.add(kind)
        neural_only = neural_damage and not kinds
        if neural_only and parts:
            kinds.add("damaged")
        if len(parts) == 2 and any(x[2] == "radiator" for x in parts):
            parts = [x for x in parts if clause[x[0] : x[1]].casefold() != "coolant"]
        if len(parts) > 1:
            f = Finding(None, None, (), "uncertain", None, clause)
        else:
            part = parts[0][2] if parts else None
            part, side, conflict = position(part, clause)
            if base and base.part and part == base.part:
                side = side or base.side
            if "broken" in kinds:
                if part in {
                    "windshield",
                    "back-windshield",
                    "window",
                    "front-window",
                    "back-window",
                }:
                    kinds.discard("broken")
                    kinds.add("glass shatter")
                elif part in {"headlight", "tail-light"}:
                    kinds.discard("broken")
                    kinds.add("lamp broken")
            neg = bool(NEGATIVE.search(clause)) and "not-running" not in kinds
            # Rule evidence has priority for explicit no-start / healthy status.
            if base and base.status == "negative":
                neg = True
            history = bool(HISTORY.search(clause)) or any(
                e["label"] == "HISTORY" for e in es
            )
            uncertain = (
                conflict
                or neural_only
                or bool(UNCERTAIN.search(clause))
                or any(e["label"] == "UNCERTAINTY" for e in es)
            )
            neural_neg = (
                any(e["label"] == "NEGATION" for e in es) and "not-running" not in kinds
            )
            replace = bool(REPLACEMENT.search(clause)) or bool(
                base and base.action == "replace"
            )
            component = bool(
                re.search(
                    r"\b(?:hinges?|locks?|latches?|handles?|mounts?|mountings?|brackets?|bulbs?|wipers?|regulators?|washers?|креплен\w*|ручк\w*|замок|петл\w*)\b",
                    clause,
                    re.I,
                )
            )
            if (
                history
                or uncertain
                or component
                or (
                    neg
                    and (replace or re.search(r"\b(?:but|однако|но)\b", clause, re.I))
                )
            ):
                status = "uncertain"
            elif neg:
                status = "negative"
            elif neural_neg:
                status = "uncertain"
            elif kinds or replace:
                status = "damage" if part else "uncertain"
            elif base and base.status == "information":
                status = "information"
            else:
                status = "uncertain"
            # Unrecognized entity is surfaced even if a known damage class is absent.
            if (
                not part
                and not kinds
                and not neural_damage
                and not any(
                    e["label"] in {"PART", "ACTION", "CONDITION", "HISTORY"} for e in es
                )
            ):
                # Preserve old explicit review behavior for non-empty unknown text.
                if not base:
                    continue
            f = Finding(
                part,
                side,
                tuple(sorted(kinds)),
                status,
                "replace" if replace and status == "damage" else None,
                clause,
            )
        findings.append(f)
        details.append(
            asdict(f)
            | {
                "measurements": sizes(clause),
                "entities": es,
                "severity_text": [e["text"] for e in es if e["label"] == "SEVERITY"],
            }
        )
    return runtime | {"findings": details, "_objects": findings}


def analyze(text):
    return analyze_report(text)["_objects"]
