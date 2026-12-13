"""Generate synthetic EN/RU NER training examples inspired by auction report styles.
Usage: python generate_auction_ner_v3.py --base synthetic_ner_en.jsonl
No scraping or external packages; exact character offsets, end exclusive.
"""

import argparse, json, random, re
from pathlib import Path
from collections import Counter

QUOTAS = {
    "raw2k": 200,
    "copart": 250,
    "iaai": 150,
    "manheim": 150,
    "cars_and_bids": 150,
    "avby": 100,
    "kufar": 100,
    "autoru": 100,
}
LABELS = {
    "PART",
    "LOCATION",
    "DAMAGE",
    "SEVERITY",
    "ACTION",
    "NEGATION",
    "UNCERTAINTY",
    "CONDITION",
    "HISTORY",
}
# Part aliases, permissible positions, and compatible defects.
PARTS = [
    (
        ["wheel", "alloy wheel", "rim"],
        "corner",
        ["curb rash", "scuffed", "scratched", "bent", "corrosion"],
    ),
    (
        ["door", "door skin"],
        "corner",
        ["dent", "heavy scratch", "paint chips", "creased", "rust"],
    ),
    (
        ["fender", "wing"],
        "frontcorner",
        ["dent", "scratch", "buckled", "corrosion", "paint peeling"],
    ),
    (
        ["quarter panel", "rear quarter"],
        "rearcorner",
        ["dent", "scratches", "creased", "rust", "scuffed"],
    ),
    (
        ["bumper", "bumper cover"],
        "end",
        ["cracked", "scuffed", "heavy scratch", "paint chips", "loose"],
    ),
    (
        ["headlight", "headlamp"],
        "frontcorner",
        ["cracked", "broken", "missing", "cloudy lens"],
    ),
    (
        ["tail light", "rear lamp"],
        "rearcorner",
        ["cracked", "broken", "missing", "water ingress"],
    ),
    (
        ["side mirror", "wing mirror"],
        "side",
        ["broken", "scratched", "cracked", "missing"],
    ),
    (["rocker panel", "sill"], "side", ["dent", "corrosion", "scraped", "rust"]),
    (["hood", "bonnet"], "none", ["dent", "hail damage", "stone chips", "buckled"]),
    (["roof"], "none", ["hail damage", "dent", "paint peeling", "scratches"]),
    (["windshield", "windscreen"], "none", ["cracked", "stone chips", "shattered"]),
    (["tailgate", "boot lid", "trunk lid"], "none", ["dent", "scratch", "corrosion"]),
    (["radiator"], "none", ["leaking", "cracked", "damaged"]),
    (["airbags"], "none", ["deployed", "damaged", "missing"]),
    (["engine"], "none", ["oil leak", "misfire", "knocking", "overheating"]),
    (["clutch"], "none", ["slipping", "worn"]),
    (["transmission", "gearbox"], "none", ["oil leak", "slipping", "shudders"]),
]
SIZES = [
    "1 To 2 Inches",
    "2 To 3 Inches",
    "4 To 5 Inches",
    "6 To 7 Inches",
    "7 To 8 Inches",
    "10 To 11 Inches",
    "< 1 Inch",
    "> 8 Inches",
    "1/2 To 1 Inch",
]
# Measurements are deliberately O: our existing nine-label schema has no MEASUREMENT.
NOISE = [
    "Two keys included.",
    "See inspection photos.",
    "Viewing by appointment.",
    "Leather seats and navigation.",
    "Mileage shown on dashboard.",
    "No reserve.",
    "Automatic climate control.",
]
RU_NOISE = [
    "Торг при осмотре.",
    "Два ключа.",
    "Салон кожа, климат и круиз.",
    "Обмен не интересует.",
    "Фото свежие.",
    "Цена обсуждается.",
    "Комплектация богатая.",
]
RU_PARTS = [
    ("переднее левое", "крыло", "мятое", "переднем левом", "крыле", "вмятина"),
    ("переднее правое", "крыло", "поцарапано", "переднем правом", "крыле", "царапины"),
    ("задняя левая", "дверь", "замята", "задней левой", "двери", "вмятина"),
    ("задняя правая", "дверь", "поцарапана", "задней правой", "двери", "царапины"),
    ("левый", "порог", "гнилой", "левом", "пороге", "коррозия"),
    ("правый", "порог", "прогнил", "правом", "пороге", "рыжики"),
    ("передний", "бампер", "треснул", "переднем", "бампере", "трещина"),
    ("задний", "бампер", "поцарапан", "заднем", "бампере", "потёртости"),
    ("левая", "фара", "не горит", "левой", "фаре", "трещина"),
    ("правая", "фара", "разбита", "правой", "фаре", "сломано крепление"),
    ("", "лобовое", "треснуло", "", "лобовом стекле", "скол"),
    ("", "капот", "мятый", "", "капоте", "сколы"),
    ("", "крыша", "помята", "", "крыше", "следы града"),
    ("заднем левом", "диске", "царапины", "заднем левом", "диске", "задиры"),
    ("переднем правом", "диске", "потёртости", "переднем правом", "диске", "царапины"),
    ("", "мотор", "троит", "", "двигателе", "течь масла"),
    ("", "коробка", "пинается", "", "коробке", "посторонний шум"),
    ("", "сцепление", "буксует", "", "сцеплении", "износ"),
]
RU_EXTRA = [
    "{PART|Днище} {NEGATION|без} {DAMAGE|ржавчины}.",
    "{PART|Мотор} {CONDITION|работает ровно}.",
    "{PART|Капот} {ACTION|красили} {HISTORY|прошлой зимой}.",
    "{PART|Лобовое стекло} {ACTION|поменяли} {HISTORY|год назад}.",
    "{UNCERTAINTY|Возможно}, {PART|радиатор} {DAMAGE|подтекает}.",
    "{PART|Коробка} {NEGATION|не требует} {ACTION|ремонта}.",
    "На {LOCATION|задней} {PART|арке} {DAMAGE|рыжики}.",
    "{PART|Фара} {ACTION|под замену}.",
    "{NEGATION|Нет} {DAMAGE|вмятин} и {DAMAGE|сколов}.",
    "{PART|Сцепление} {ACTION|меняли} {HISTORY|недавно}.",
    "{UNCERTAINTY|Похоже}, {PART|ступичный подшипник} {DAMAGE|гудит}.",
    "{PART|АКПП} {CONDITION|переключается плавно}.",
]


def mark(label, s):
    return "{" + label + "|" + s + "}" if s else ""


def render(s):
    out = []
    entities = []
    cursor = 0
    pos = 0
    for m in re.finditer(r"\{([A-Z]+)\|([^{}]+)\}", s):
        prefix = s[cursor : m.start()]
        out.append(prefix)
        pos += len(prefix)
        label, word = m.groups()
        out.append(word)
        entities.append(dict(text=word, label=label, start=pos, end=pos + len(word)))
        pos += len(word)
        cursor = m.end()
    out.append(s[cursor:])
    return "".join(out), entities


def location(rng, mode, style):
    if mode == "none":
        return ""
    if mode == "end":
        return rng.choice(["front", "rear"])
    if mode == "side":
        return rng.choice(
            ["left", "right"]
            if style != "raw2k"
            else ["n/s", "o/s", "nearside", "offside", "n /s", "o /s"]
        )
    ends = (
        ["front", "rear"]
        if mode == "corner"
        else ["front"] if mode == "frontcorner" else ["rear"]
    )
    end = rng.choice(ends)
    side = rng.choice(["left", "right"])
    if style == "raw2k":
        uk = "n/s" if side == "left" else "o/s"
        return rng.choice(
            [
                f"{uk} {end}",
                f"{uk}/{end[0]}",
                f"{end} {side}",
                f'{uk.replace("/", " /")} {end}',
            ]
        )
    if style == "manheim":
        return rng.choice(
            [
                ("L" if side == "left" else "R") + ("F" if end == "front" else "R"),
                f"{side} {end}",
            ]
        )
    return (
        rng.choice([f"{side} {end}", f"{end} {side}"])
        if style == "cars_and_bids"
        else f"{side} {end}"
    )


def en_clause(rng, style, part=None):
    aliases, mode, defects = part or rng.choice(PARTS)
    alias = rng.choice(aliases)
    loc = location(rng, mode, style)
    # Rear quarter already contains its longitudinal location.
    if alias == "rear quarter" and loc:
        loc = re.sub(r"\brear\b", "", loc).strip() or loc
    if style in ("copart", "iaai", "manheim"):
        alias = alias.title()
        loc = loc if loc.isupper() else loc.title()
    p = mark("PART", alias)
    l = mark("LOCATION", loc)
    head = " ".join(x for x in (l, p) if x)
    defect = rng.choice(defects)
    d = mark(
        "DAMAGE", defect.title() if style in ("copart", "iaai", "manheim") else defect
    )
    if (
        defect
        in (
            "dent",
            "scratch",
            "scratches",
            "curb rash",
            "corrosion",
            "rust",
            "scuffed",
            "paint chips",
        )
        and rng.random() < 0.18
    ):
        d = (
            mark(
                "SEVERITY",
                (
                    rng.choice(["Minor", "Moderate", "Severe"])
                    if style in ("copart", "iaai", "manheim")
                    else rng.choice(["minor", "moderate", "severe"])
                ),
            )
            + " "
            + d
        )
    if style == "raw2k":
        return rng.choice(
            [
                head,
                head + " " + d,
                mark("DAMAGE", "damage") + " to " + head,
                head + ": " + d,
            ]
        )
    if style in ("copart", "iaai", "manheim"):
        # Do not attach inch dimensions to mechanical faults.
        measured = mode != "none" or alias.lower() in (
            "hood",
            "bonnet",
            "roof",
            "windshield",
            "windscreen",
            "tailgate",
            "boot lid",
            "trunk lid",
        )
        size = (
            " (" + rng.choice(SIZES) + ")"
            if measured
            and rng.random() < 0.75
            and defect
            not in (
                "missing",
                "broken",
                "shattered",
                "water ingress",
                "cloudy lens",
                "loose",
            )
            else ""
        )
        if style == "manheim":
            size = (
                size.replace(" Inches", '"')
                .replace(" Inch", '"')
                .replace(" To ", " to ")
            )
            return (
                head
                + " | "
                + d
                + size
                + (
                    rng.choice(
                        [
                            "",
                            " | " + mark("ACTION", "Repair Required"),
                            " | " + mark("ACTION", "Inspection Required"),
                        ]
                    )
                    if rng.random() < 0.25
                    else ""
                )
            )
        sep = rng.choice(["-", " - ", ": "])
        return head + sep + d + size
    nouns = {
        "curb rash",
        "corrosion",
        "rust",
        "dent",
        "heavy scratch",
        "paint chips",
        "scratch",
        "scratches",
        "paint peeling",
        "stone chips",
        "hail damage",
        "cloudy lens",
        "water ingress",
        "oil leak",
        "misfire",
    }
    if defect in nouns:
        article = (
            "a "
            if defect
            in (
                "dent",
                "heavy scratch",
                "scratch",
                "cloudy lens",
                "oil leak",
                "misfire",
            )
            else ""
        )
        return rng.choice(
            [
                d + " on the " + head,
                head + " has " + article + d,
                head + ": " + d,
                "The seller notes " + d + " on the " + head,
            ]
        )
    if defect in ("leaking", "knocking", "overheating", "slipping", "shudders"):
        verb = " " if defect == "shudders" else " is "
        return rng.choice([head + verb + d, head + ": " + d])
    return rng.choice([head + " is " + d, head + ": " + d])


EN_CONTEXT = [
    "{NEGATION|No} {DAMAGE|structural damage} reported.",
    "{PART|Engine} {CONDITION|starts but does not drive}.",  # replaced below: vehicle, not engine, drives
    "{PART|Bumper} {ACTION|repainted} {HISTORY|last summer}.",
    "{PART|Clutch} {CONDITION|high biting point}.",
    "{UNCERTAINTY|Possible} {DAMAGE|oil leak} from the {PART|engine}.",
    "{PART|Airbags} {NEGATION|not} {DAMAGE|deployed}.",
    "{PART|Windshield} {ACTION|requires replacement}.",
    "{PART|Gearbox} {CONDITION|shifts smoothly}.",
    "{PART|Engine} {CONDITION|does not start}.",
    "{SEVERITY|Minor} {DAMAGE|wear and tear}.",
    "{LOCATION|Front} {PART|bumper cover} {ACTION|replaced} {HISTORY|before current ownership}.",
    "{NEGATION|No} {DAMAGE|oil leaks}.",
    "{CONDITION|Runs and drives}.",
    "{PART|Brakes} {UNCERTAINTY|may} {ACTION|need inspection}.",
]
EN_CONTEXT[1] = "{CONDITION|Starts but does not drive}."


def generate_en(rng, style, i):
    if i % 10 == 0:
        # Negative examples: sales/feature text, not faults.
        return " ".join(rng.sample(NOISE, 3))
    if style == "iaai" and i % 3 == 0:
        area = rng.choice(
            ["Front End", "Rear", "Left Side", "Right Side", "Undercarriage"]
        )
        damage = rng.choice(["Collision", "Flood", "Hail", "Vandalism", "Fire"])
        return (
            "Loss: "
            + mark("DAMAGE", damage)
            + "; Primary Damage: "
            + mark("LOCATION", area)
            + "; "
            + rng.choice(EN_CONTEXT)
        )
    if style == "cars_and_bids" and i % 4 == 0:
        return (
            "Known flaws: "
            + en_clause(rng, style)
            + ". "
            + rng.choice(EN_CONTEXT)
            + " "
            + rng.choice(NOISE)
        )
    if style == "raw2k":
        count = rng.choice([2, 3, 4, 5, 7])
    else:
        count = 1 if i % 4 in (0, 1) else rng.choice([2, 3, 4])
    chosen = rng.sample(PARTS, count)
    pieces = [en_clause(rng, style, p) for p in chosen]
    if style == "copart" and i % 7 == 0:
        # Bilingual repeated headings in some exported/translated reports.
        trans = {
            "Left Front": "Передний левый",
            "Right Front": "Передний правый",
            "Left Rear": "Задний левый",
            "Right Rear": "Задний правый",
            "Front": "Передний",
            "Rear": "Задний",
            "Left": "Левый",
            "Right": "Правый",
        }
        expanded = []
        for piece in pieces:
            m = re.match(r"\{LOCATION\|([^}]+)\}", piece)
            if m and m[1] in trans:
                expanded.append(mark("LOCATION", trans[m[1]]))
            expanded.append(piece)
        pieces = expanded
    if i % 3 == 0:
        pieces.append(rng.choice(EN_CONTEXT))
    if i % 5 == 0:
        pieces.append(rng.choice(NOISE))
    sep = (
        ", "
        if style == "raw2k"
        else "\n" if style in ("copart", "iaai", "manheim") else "; "
    )
    text = sep.join(pieces)
    if i % 9 == 0:
        text = text.upper()
    return text


def generate_ru(rng, style, i):
    if i % 10 == 0:
        return " ".join(rng.sample(RU_NOISE, 3))
    items = rng.sample(RU_PARTS, rng.choice([1, 2, 3]))
    pieces = []
    for loc, p, d, loc2, p2, d2 in items:
        l = mark("LOCATION", loc)
        part = mark("PART", p)
        defect = mark("DAMAGE", d)
        l2 = mark("LOCATION", loc2)
        part2 = mark("PART", p2)
        defect2 = mark("DAMAGE", d2)
        first = " ".join(x for x in (l, part, defect) if x)
        second = "На " + " ".join(x for x in (l2, part2, defect2) if x)
        # Match natural grammar for wheel entries already in locative form.
        if p == "диске":
            first = second
        pieces.append(rng.choice([first, second]))
    if i % 2 == 0:
        pieces.append(rng.choice(RU_EXTRA))
    if i % 3 == 0:
        pieces.insert(0, rng.choice(RU_NOISE))
    if i % 4 == 0:
        pieces.append(rng.choice(RU_NOISE))
    text = (", " if style == "kufar" else ". " if style == "avby" else "\n").join(
        s.rstrip(".") for s in pieces
    )
    return text + ("." if style != "kufar" else "")


def norm(t):
    return " ".join(t.casefold().split())


def load(p):
    return [
        json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()
    ]


def write(p, rows):
    with p.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def generate(base, seed=2026):
    rng = random.Random(seed)
    seen = {norm(x["text"]) for x in base}
    new = []
    # Exclude exact diagnostic examples, including individual rows already discussed.
    diagnostic = {
        norm(f"{loc} Wheel-Curb Rash ({size})")
        for loc, size in [
            ("Left Front", "9 To 10 Inches"),
            ("Right Front", "> 12 Inches"),
            ("Left Rear", "5 To 6 Inches"),
            ("Right Rear", "3 To 4 Inches"),
        ]
    }
    for style, n in QUOTAS.items():
        lang = "ru" if style in ("avby", "kufar", "autoru") else "en"
        for i in range(n):
            for attempt in range(500):
                template = (
                    generate_en(rng, style, i)
                    if lang == "en"
                    else generate_ru(rng, style, i)
                )
                t, ents = render(template)
                key = norm(t)
                if key in seen or any(x in key for x in diagnostic):
                    continue
                if i % 10 != 0 and not ents:
                    continue
                end = 0
                for e in ents:
                    assert e["label"] in LABELS and 0 <= end <= e["start"] < e[
                        "end"
                    ] <= len(t)
                    assert t[e["start"] : e["end"]] == e["text"]
                    end = e["end"]
                assert "{" not in t and "}" not in t
                seen.add(key)
                new.append(
                    dict(
                        id=f"synthetic-v3-{style}-{i+1:04d}",
                        text=t,
                        language=lang,
                        source="synthetic",
                        style=style,
                        entities=ents,
                        annotation_method="template_offsets",
                        reviewed=False,
                        split="train",
                    )
                )
                break
            else:
                raise RuntimeError(f"not enough variety {style}/{i}")
    rng.shuffle(new)
    return new


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=Path, default=Path("synthetic_ner_en.jsonl"))
    ap.add_argument("--output", type=Path, default=Path("synthetic_ner_v3.jsonl"))
    ap.add_argument(
        "--additional",
        type=Path,
        default=Path("synthetic_ner_auction_additional.jsonl"),
    )
    args = ap.parse_args()
    base = load(args.base)
    new = generate(base)
    combined = base + new
    assert len({r["id"] for r in combined}) == len(combined)
    assert len({norm(r["text"]) for r in combined}) == len(combined)
    write(args.output, combined)
    write(args.additional, new)
    print("Additional", len(new), Counter(r["style"] for r in new))
    print("Languages", Counter(r["language"] for r in combined))
    print("Entities", Counter(e["label"] for r in new for e in r["entities"]))
    print("Empty additional", sum(not r["entities"] for r in new))
