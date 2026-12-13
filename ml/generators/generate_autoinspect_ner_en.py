"""Synthetic bilingual NER training data for AutoInspect AI (Python stdlib only).
Run: python generate_autoinspect_ner_en.py --output synthetic_ner_en.jsonl
Default: 2400 English + 1200 Russian training examples.
Offsets are Python character indices, end exclusive. Not real listings.
"""

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

LABELS = (
    "PART",
    "LOCATION",
    "DAMAGE",
    "SEVERITY",
    "ACTION",
    "NEGATION",
    "UNCERTAINTY",
    "CONDITION",
    "HISTORY",
)
SEED = 42
# Scenario quotas per language, including truly empty annotations.
QUOTAS = {
    "current": 370,
    "negated": 150,
    "historical": 140,
    "uncertain": 150,
    "action": 140,
    "condition": 130,
    "irrelevant": 120,
}
assert sum(QUOTAS.values()) == 1200
# Each item: semantic part ID, compatible defect family, EN aliases, RU aliases,
# location type (used to avoid assigning left/right to a hood or an engine).
PARTS = [
    ("hood", "metal", ["bonnet", "hood"], ["капот"], "none"),
    (
        "bumper",
        "plastic",
        ["bumper", "bumper cover"],
        ["бампер", "накладка бампера"],
        "end",
    ),
    ("wing", "metal", ["wing", "fender"], ["крыло"], "corner"),
    (
        "quarter",
        "metal",
        ["quarter panel", "rear quarter panel"],
        ["заднее крыло", "боковина"],
        "side",
    ),
    ("door", "metal", ["door", "door panel"], ["дверь", "панель двери"], "corner"),
    ("sill", "metal", ["sill", "rocker panel"], ["порог"], "side"),
    ("roof", "metal", ["roof", "roof panel"], ["крыша", "панель крыши"], "none"),
    (
        "tailgate",
        "metal",
        ["tailgate", "boot lid", "trunk lid"],
        ["крышка багажника", "дверь багажника"],
        "none",
    ),
    (
        "grille",
        "plastic",
        ["radiator grille", "grille"],
        ["решётка радиатора", "решетка радиатора"],
        "none",
    ),
    (
        "mirror",
        "plastic",
        ["door mirror", "wing mirror", "side mirror"],
        ["боковое зеркало", "зеркало"],
        "side",
    ),
    (
        "windshield",
        "glass",
        ["windscreen", "windshield"],
        ["лобовое стекло", "ветровое стекло"],
        "none",
    ),
    ("rear_window", "glass", ["rear window", "rear screen"], ["заднее стекло"], "none"),
    (
        "door_glass",
        "glass",
        ["door glass", "side window"],
        ["боковое стекло", "стекло двери"],
        "corner",
    ),
    (
        "headlamp",
        "light",
        ["headlight", "headlamp", "headlight lens"],
        ["фара", "передняя фара", "стекло фары"],
        "side",
    ),
    (
        "tail_lamp",
        "light",
        ["tail light", "rear lamp", "taillight"],
        ["задний фонарь", "стоп-сигнал"],
        "side",
    ),
    (
        "fog_lamp",
        "light",
        ["fog light", "fog lamp"],
        ["противотуманная фара", "противотуманка"],
        "side",
    ),
    ("engine", "engine", ["engine", "motor"], ["двигатель", "мотор", "ДВС"], "none"),
    (
        "gearbox",
        "gearbox",
        ["gearbox", "transmission", "automatic transmission"],
        ["КПП", "коробка передач", "АКПП"],
        "none",
    ),
    (
        "radiator",
        "cooling",
        ["radiator", "coolant radiator"],
        ["радиатор охлаждения", "радиатор"],
        "none",
    ),
    (
        "suspension",
        "suspension",
        ["suspension", "shock absorber", "strut"],
        ["подвеска", "амортизатор", "стойка"],
        "corner",
    ),
    (
        "battery",
        "electrical",
        ["battery", "12V battery"],
        ["аккумулятор", "АКБ"],
        "none",
    ),
    (
        "alternator",
        "electrical",
        ["alternator", "starter"],
        ["генератор", "стартер"],
        "none",
    ),
    (
        "airbag",
        "srs",
        ["airbag", "airbags"],
        ["подушка безопасности", "подушки безопасности"],
        "none",
    ),
    (
        "brakes",
        "brakes",
        ["brakes", "brake system"],
        ["тормоза", "тормозная система"],
        "end",
    ),
    (
        "handle",
        "plastic",
        ["door handle", "outer door handle"],
        ["ручка двери", "наружная ручка"],
        "corner",
    ),
    (
        "ac",
        "electrical",
        ["air conditioning", "AC compressor"],
        ["кондиционер", "компрессор кондиционера"],
        "none",
    ),
]
DEFECTS = {
    "metal": {
        "en": [
            "dented",
            "scratched",
            "rust spots",
            "paint peeling",
            "creased",
            "corrosion",
            "bent",
        ],
        "ru": [
            "вмятина",
            "царапины",
            "коррозия",
            "сколы краски",
            "деформация",
            "рыжики",
            "отслоение краски",
        ],
    },
    "plastic": {
        "en": [
            "cracked",
            "scratched",
            "broken",
            "missing",
            "loose",
            "broken mounting tabs",
        ],
        "ru": [
            "трещина",
            "царапины",
            "сломано крепление",
            "отсутствует",
            "повреждение",
            "разбит",
        ],
    },
    "glass": {
        "en": ["cracked", "shattered", "chipped", "broken", "stone chips"],
        "ru": ["трещина", "сколы", "разбито", "повреждение", "трещины"],
    },
    "light": {
        "en": [
            "cracked",
            "broken",
            "not working",
            "missing",
            "water ingress",
            "cloudy lens",
        ],
        "ru": [
            "трещина",
            "не работает",
            "отсутствует",
            "запотевание",
            "разбито",
            "повреждение креплений",
        ],
    },
    "engine": {
        "en": ["misfire", "oil leak", "overheating", "knocking", "loss of power"],
        "ru": ["троит", "течь масла", "перегрев", "стук", "потеря мощности"],
    },
    "gearbox": {
        "en": ["slipping", "oil leak", "shudders", "noisy", "won’t engage"],
        "ru": [
            "пробуксовка",
            "течь масла",
            "пинки",
            "посторонний шум",
            "не включаются передачи",
        ],
    },
    "cooling": {
        "en": ["leak", "coolant leak", "cracked", "damaged"],
        "ru": ["течь", "утечка антифриза", "трещина", "повреждение"],
    },
    "suspension": {
        "en": ["knocking", "play", "damaged", "worn"],
        "ru": ["стук", "люфт", "повреждение", "износ"],
    },
    "electrical": {
        "en": ["not working", "intermittent fault", "faulty"],
        "ru": ["не работает", "периодический отказ", "неисправность"],
    },
    "srs": {
        "en": ["deployed", "damaged", "missing"],
        "ru": ["срабатывание", "повреждение", "отсутствуют"],
    },
    "brakes": {
        "en": ["noise", "worn", "faulty", "weak braking"],
        "ru": ["шум", "износ", "неисправность", "слабое торможение"],
    },
}
LOC = {
    "en": {
        "none": [""],
        "end": ["front", "rear", ""],
        "side": [
            "left",
            "right",
            "N/S",
            "O/S",
            "nearside",
            "offside",
            "driver side",
            "passenger side",
            "",
        ],
        "corner": [
            "front left",
            "front right",
            "rear left",
            "rear right",
            "N/S/F",
            "O/S/F",
            "N/S/R",
            "O/S/R",
            "left",
            "right",
            "",
        ],
    },
    "ru": {
        "none": [""],
        "end": ["спереди", "сзади", ""],
        "side": ["слева", "справа", "с левой стороны", "с правой стороны", ""],
        "corner": [
            "спереди слева",
            "спереди справа",
            "сзади слева",
            "сзади справа",
            "слева",
            "справа",
            "",
        ],
    },
}
NOISE = {
    "en": [
        "Clean title.",
        "Heated seats and cruise control.",
        "LED headlights, Bluetooth and navigation.",
        "No trades.",
        "Cash only.",
        "Price negotiable.",
        "Two keys.",
        "Service book included.",
        "Forward collision warning.",
        "Viewing by appointment.",
        "Alloy wheels.",
        "Selling due to relocation.",
        "Automatic climate control.",
        "See photos.",
        "One previous owner.",
        "Interior in black leather.",
        "Built from scratch as a project.",
        "Airbag occupancy sensor.",
        "Rear view camera.",
        "Please read the advert.",
    ],
    "ru": [
        "Торг у капота.",
        "Обмен не интересует.",
        "Два ключа.",
        "Климат-контроль и круиз.",
        "Камера заднего вида.",
        "Салон кожа.",
        "Комплектация богатая.",
        "Продаю в связи с переездом.",
        "Цена обсуждается.",
        "Смотрите фото.",
        "Один владелец.",
        "Литые диски.",
        "Осмотр по договорённости.",
        "Без торга.",
        "Сервисная книжка в наличии.",
        "Подогрев сидений.",
        "Система предупреждения столкновений.",
        "Датчик давления в шинах.",
        "Мультируль и Bluetooth.",
        "Вопросы при осмотре.",
    ],
}
ACTIONS = {
    "en": [
        "needs replacement",
        "requires repair",
        "needs checking",
        "inspection required",
        "replacement recommended",
        "requires diagnosis",
    ],
    "ru": [
        "под замену",
        "требуется ремонт",
        "нужна диагностика",
        "нужно проверить",
        "требуется замена",
        "необходим осмотр",
    ],
}
UNC = {
    "en": ["possible", "suspected", "probably", "may have", "possibly"],
    "ru": ["возможно", "предположительно", "подозрение на", "вероятно", "может быть"],
}
# Exact labelled phrases. The markup is consumed by render(), not saved in text.


def mark(label, s):
    return "{" + label + "|" + s + "}" if s else ""


def render(s):
    out, entities, pos, size = [], [], 0, 0
    for m in re.finditer(r"\{([A-Z]+)\|([^{}]+)\}", s):
        prefix = s[pos : m.start()]
        out.append(prefix)
        size += len(prefix)
        label, value = m.groups()
        out.append(value)
        entities.append(
            {"text": value, "label": label, "start": size, "end": size + len(value)}
        )
        size += len(value)
        pos = m.end()
    out.append(s[pos:])
    text = "".join(out)
    return text, entities


def part_phrase(rng, lang, row):
    key, family, en, ru, loc_type = row
    name = mark("PART", rng.choice(en if lang == "en" else ru))
    location = mark("LOCATION", rng.choice(LOC[lang][loc_type]))
    if lang == "en":
        return " ".join(x for x in (location, name) if x)
    return " ".join(x for x in (name, location) if x)


def choose_part(rng, excluded=()):
    # Balanced sampling by defect family rather than number of aliases.
    available = [p for p in PARTS if p[0] not in excluded]
    family = rng.choice(sorted({p[1] for p in available}))
    return rng.choice([p for p in available if p[1] == family])


def clause(rng, lang, scenario, excluded=(), extended=False):
    row = choose_part(rng, excluded)
    key, family = row[:2]
    p = part_phrase(rng, lang, row)
    d = mark("DAMAGE", rng.choice(DEFECTS[family][lang]))
    a = mark("ACTION", rng.choice(ACTIONS[lang]))
    u = mark("UNCERTAINTY", rng.choice(UNC[lang]))
    s = mark(
        "SEVERITY",
        rng.choice(
            ["minor", "moderate", "severe", "slight", "extensive"]
            if lang == "en"
            else ["небольшие", "серьёзные", "значительные", "незначительные"]
        ),
    )
    # Severity attached to general damage noun when inflection is uncertain.
    general = mark("DAMAGE", "damage" if lang == "en" else "повреждения")
    if lang == "en":
        templates = {
            "current": [
                f"{p}: {d}.",
                f"Known issue: {p} - {d}.",
                f"{d} ({p}).",
                f"{p} has {s} {general}.",
                f"Damage report: {p}, {d}.",
                f"{p} / {d}; {a}.",
            ],
            "negated": [
                f'{p}: {mark("NEGATION","no")} {general}.',
                f'{mark("NEGATION","no signs of")} {general} on {p}.',
                f'{p}: {general} {mark("NEGATION","not reported")}.',
                f'{p} - {mark("NEGATION","no")} {mark("DAMAGE","visible damage")}.',
            ],
            "historical": [
                f'{mark("HISTORY","previously")} {mark("ACTION","replaced")} {p}.',
                f'{mark("HISTORY","prior repairs")}: {p} {mark("ACTION","replacement")}.',
                f'{p}: {mark("HISTORY","old")} {general}, {mark("ACTION","repaired")}.',
                f'{p} {mark("ACTION","repaired")} {mark("HISTORY","last year")}.',
            ],
            "uncertain": [
                f"{p}: {u} {general}.",
                f'{u} {general} ({p}); {mark("ACTION","inspection required")}.',
                f'{p} {mark("UNCERTAINTY","may")} {mark("ACTION","need replacement")}.',
                f'{p}: {mark("UNCERTAINTY","suspected")} {mark("DAMAGE","fault")}.',
            ],
            "action": [
                f"{p} {a}.",
                f"Repair notes: {p} - {a}.",
                f"{a}: {p}.",
                f"{p}: {d}; {a}.",
            ],
        }
        if extended:
            templates["current"] += [
                f"There is {s} {general} to the {p}.",
                f"Issues noted during inspection: {p} ({d}).",
                f"{p} — {d}; see pictures for details.",
                f"The {p} shows {s} {general}.",
                f"Inspection of the {p}: {d}.",
                f"Noted on walkaround: {p}, {d}.",
            ]
            templates["negated"] += [
                f'The {p} shows {mark("NEGATION","no signs of")} {general}.',
                f'{mark("NEGATION","No")} {general} was found on the {p}.',
                f'The {p} is {mark("NEGATION","free of")} {general}.',
            ]
            templates["historical"] += [
                f'The {p} was {mark("ACTION","replaced")} {mark("HISTORY","by the previous owner")}.',
                f'{mark("HISTORY","Last year")} the {p} was {mark("ACTION","repaired")}.',
                f'{mark("HISTORY","Work already carried out")}: {mark("ACTION","repair")} of the {p}.',
            ]
            templates["uncertain"] += [
                f'There {mark("UNCERTAINTY","may be")} {general} to the {p}.',
                f'The {p} {mark("UNCERTAINTY","might")} {mark("ACTION","need repair")}.',
                f'{mark("UNCERTAINTY","Not sure if")} the {p} {mark("ACTION","needs replacement")}.',
            ]
            templates["action"] += [
                f"The {p} {a}.",
                f"To be addressed: {p} — {a}.",
                f'The {p} will {mark("ACTION","need attention")}.',
            ]
        if scenario == "condition":
            c = rng.choice(
                [
                    f'{mark("PART","engine")} {mark("CONDITION",x)}.'
                    for x in [
                        "starts",
                        "does not start",
                        "runs rough",
                        "runs smoothly",
                        "starts then stalls",
                    ]
                ]
                + [
                    mark("CONDITION", x) + "."
                    for x in [
                        "runs and drives",
                        "not running",
                        "starts but does not drive",
                        "drivable",
                        "non-runner",
                    ]
                ]
                + [
                    f'{mark("PART","transmission")} {mark("CONDITION",x)}.'
                    for x in ["shifts normally", "does not engage"]
                ]
            )
            return c, "vehicle_condition"
    else:
        templates = {
            "current": [
                f"{p}: {d}.",
                f"Из нюансов: {p} — {d}.",
                f"{d} ({p}).",
                f"{p}: {s} {general}.",
                f"По состоянию: {p}, {d}.",
                f"{p}: {d}; {a}.",
            ],
            "negated": [
                f'{p}: {mark("NEGATION","нет")} {mark("DAMAGE","повреждений")}.',
                f'{p} {mark("NEGATION","без")} {mark("DAMAGE","повреждений")}.',
                f'{p}: {mark("DAMAGE","дефекты")} {mark("NEGATION","не обнаружены")}.',
                f'{p}: {mark("NEGATION","нет")} {mark("DAMAGE","видимых повреждений")}.',
            ],
            "historical": [
                f'{p}: {mark("HISTORY","ранее")} был выполнен {mark("ACTION","ремонт")}.',
                f'{mark("HISTORY","из прошлых работ")}: {mark("ACTION","замена")} ({p}).',
                f'{p}: {mark("HISTORY","старые")} {general}, выполнен {mark("ACTION","ремонт")}.',
                f'{p}: {mark("ACTION","замена")} {mark("HISTORY","в прошлом году")}.',
            ],
            "uncertain": [
                f"{p}: {u} {general}.",
                f'{mark("UNCERTAINTY","подозрение на")} {mark("DAMAGE","неисправность")} ({p}), {mark("ACTION","нужна диагностика")}.',
                f'{p}: {mark("UNCERTAINTY","возможно")} {mark("ACTION","потребуется замена")}.',
                f'{p}: {mark("UNCERTAINTY","предположительно")} {mark("DAMAGE","дефект")}.',
            ],
            "action": [
                f"{p} — {a}.",
                f"По ремонту: {p}, {a}.",
                f"{a}: {p}.",
                f"{p}: {d}; {a}.",
            ],
        }
        if scenario == "condition":
            c = rng.choice(
                [
                    f'{mark("PART",name)} {mark("CONDITION",x)}.'
                    for name in ["двигатель", "мотор"]
                    for x in [
                        "запускается",
                        "не заводится",
                        "работает ровно",
                        "заводится и глохнет",
                    ]
                ]
                + [
                    mark("CONDITION", x) + "."
                    for x in [
                        "на ходу",
                        "не на ходу",
                        "заводится, но не едет",
                        "ездит каждый день",
                    ]
                ]
                + [
                    f'{mark("PART","КПП")} {mark("CONDITION",x)}.'
                    for x in ["переключается нормально", "не включается"]
                ]
            )
            return c, "vehicle_condition"
    return rng.choice(templates[scenario]), key


# Natural constructions with explicit grammar and additional auction-style terms.
EXTRA = {
    "en": [
        "{LOCATION|N/S/F} {PART|wing} {DAMAGE|dented}.",
        "{LOCATION|O/S/R} {PART|door} {DAMAGE|scratched}.",
        "{DAMAGE|Crack} in the {PART|windscreen}.",
        "{PART|Engine} {CONDITION|does not start}.",
        "{PART|Airbags} {DAMAGE|deployed}.",
        "{NEGATION|No} {DAMAGE|frame damage}.",
        "{LOCATION|Front end} {DAMAGE|damage}.",
        "{LOCATION|Rear end} {DAMAGE|damage}.",
        "{PART|Headlight} on the {LOCATION|left} {DAMAGE|not working}.",
        "{DAMAGE|Oil leak} from the {PART|engine}.",
        "{PART|Gearbox} {UNCERTAINTY|possibly} {ACTION|needs replacement}.",
        "{PART|Bumper} {ACTION|replaced} {HISTORY|after a previous accident}.",
        "{NEGATION|No} {DAMAGE|dents} or {DAMAGE|scratches}.",
        "{PART|Radiator} {DAMAGE|leaking}.",
        "{SEVERITY|Deep} {DAMAGE|scratch} on the {LOCATION|right} {PART|door}.",
        "{PART|Check engine light} {CONDITION|is on}.",
        "{PART|Transmission} {DAMAGE|shudders and slips}.",
    ],
    "ru": [
        "{DAMAGE|Помято} {LOCATION|переднее левое} {PART|крыло}.",
        "{LOCATION|Правая передняя} {PART|дверь} {ACTION|под замену}.",
        "{DAMAGE|Трещина} на {PART|лобовом стекле}.",
        "{PART|Двигатель} {CONDITION|не запускается}.",
        "{DAMAGE|Сработали} {PART|подушки безопасности}.",
        "{NEGATION|Нет} {DAMAGE|повреждений} {PART|лонжеронов}.",
        "{DAMAGE|Удар} в {LOCATION|переднюю часть}.",
        "{DAMAGE|Удар} в {LOCATION|заднюю часть}.",
        "{LOCATION|Левая} {PART|фара} {DAMAGE|не горит}.",
        "{DAMAGE|Течёт масло} из {PART|двигателя}.",
        "{PART|Коробка} {UNCERTAINTY|возможно} {ACTION|под замену}.",
        "{PART|Бампер} {ACTION|меняли} {HISTORY|после прошлого ДТП}.",
        "{NEGATION|Без} {DAMAGE|вмятин} и {DAMAGE|царапин}.",
        "{PART|Радиатор} {DAMAGE|течёт}.",
        "{SEVERITY|Глубокая} {DAMAGE|царапина} на {LOCATION|правой} {PART|двери}.",
        "{DAMAGE|Горит} {PART|Check Engine}.",
        "{PART|АКПП} {DAMAGE|пинается}.",
    ],
}


def generate(seed=SEED):
    rng = random.Random(seed)
    data = []
    seen = set()
    for lang, offset in (("en", 0), ("ru", 0), ("en", 1)):
        for scenario, quota in QUOTAS.items():
            made = 0
            tries = 0
            while made < quota:
                tries += 1
                if tries > quota * 100:
                    raise RuntimeError(f"not enough variety {lang}/{scenario}")
                if scenario == "irrelevant":
                    pieces = rng.sample(NOISE[lang], rng.choice([2, 3, 4]))
                else:
                    first, key = clause(rng, lang, scenario, extended=bool(offset))
                    pieces = [first]
                    # Mix distinct parts/statuses within one record; preserve each clause's context.
                    if rng.random() < 0.42:
                        other = rng.choice(
                            ["current", "negated", "historical", "uncertain", "action"]
                        )
                        second, _ = clause(
                            rng, lang, other, excluded=(key,), extended=bool(offset)
                        )
                        pieces.append(second)
                    # A curated extra is used only alongside a primary clause, so all quotas
                    # still describe the primary scenario, not the only label in the record.
                    # Use extras sparingly and do not add them to negative-only examples.
                    if (
                        scenario == "current"
                        and len(pieces) == 1
                        and rng.random() < 0.22
                    ):
                        pieces = [rng.choice(EXTRA[lang]), rng.choice(NOISE[lang])]
                    if rng.random() < 0.65:
                        pieces.insert(
                            rng.choice([0, len(pieces)]), rng.choice(NOISE[lang])
                        )
                    if rng.random() < 0.18:
                        pieces.append(rng.choice(NOISE[lang]))
                joined = rng.choice([" ", "  ", "\n", " "]).join(pieces)
                text, entities = render(joined)
                normalized = " ".join(text.casefold().split())
                if normalized in seen:
                    continue
                if scenario != "irrelevant" and not entities:
                    continue
                # Validate all offsets and labels; ensure stable ordering and no overlap.
                end = 0
                for e in entities:
                    assert e["label"] in LABELS and 0 <= end <= e["start"] < e[
                        "end"
                    ] <= len(text)
                    assert text[e["start"] : e["end"]] == e["text"]
                    end = e["end"]
                assert "{" not in text and "}" not in text
                seen.add(normalized)
                made += 1
                data.append(
                    {
                        "id": f"synthetic-{lang}-{scenario}-{made+offset*quota:04d}",
                        "text": text,
                        "language": lang,
                        "source": "synthetic",
                        "scenario": scenario,
                        "entities": entities,
                        "annotation_method": "template_offsets",
                        "reviewed": False,
                        "split": "train",
                    }
                )
    rng.shuffle(data)
    assert len(data) == 3600 and len(seen) == 3600
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, default=Path("synthetic_ner_en.jsonl"))
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()
    data = generate(args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as f:
        for row in data:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("Records:", len(data))
    print("Languages:", dict(Counter(r["language"] for r in data)))
    print("Empty:", sum(not r["entities"] for r in data))
    for lang in ("en", "ru"):
        print(
            lang,
            dict(
                Counter(
                    e["label"]
                    for r in data
                    if r["language"] == lang
                    for e in r["entities"]
                )
            ),
        )
    print("Saved:", args.output)


if __name__ == "__main__":
    main()
