"""Preliminary, explainable repair suggestions; no physical diagnosis or price guesses."""

import re
from collections import defaultdict
from nlp_analyzer import analyze

# key: Russian label, tariff search term, existing catalogue slug, paired
PARTS = {
    "back-bumper": ("Задний бампер", "бампер", "bamper-zadniy", False),
    "back-door": ("Задняя боковая дверь", "двер", "dver", True),
    "back-wheel": ("Заднее колесо", "колес", "", True),
    "back-window": ("Заднее боковое стекло", "стекл", "", True),
    "back-windshield": ("Заднее стекло", "стекл", "", False),
    "fender": ("Переднее крыло", "крыл", "krylo", True),
    "front-bumper": ("Передний бампер", "бампер", "bamper-peredniy", False),
    "front-door": ("Передняя дверь", "двер", "dver", True),
    "front-wheel": ("Переднее колесо", "колес", "", True),
    "front-window": ("Переднее боковое стекло", "стекл", "", True),
    "grille": ("Решётка радиатора", "решет", "", False),
    "headlight": ("Передняя фара", "фар", "fara", True),
    "hood": ("Капот", "капот", "kapot", False),
    "license-plate": ("Номерной знак", "номер", "", False),
    "mirror": ("Зеркало", "зеркал", "zerkalo", True),
    "quarter-panel": ("Заднее крыло", "крыл", "", True),
    "rocker-panel": ("Порог", "порог", "", True),
    "roof": ("Крыша", "крыш", "", False),
    "tail-light": ("Задний фонарь", "фонар", "fonar", True),
    "trunk": ("Крышка багажника", "багаж", "", False),
    "windshield": ("Лобовое стекло", "стекл", "steklo-lobovoe", False),
    "engine": ("Двигатель", "двигател", "", False),
    "clutch": ("Сцепление", "сцеплен", "", False),
    "gearbox": ("КПП", "коробк", "", False),
    "suspension": ("Подвеска", "подвеск", "", False),
    "radiator": ("Радиатор охлаждения", "радиатор", "", False),
    "cooling-system": ("Система охлаждения", "охлажден", "", False),
    "ac-radiator": ("Радиатор кондиционера", "кондиционер", "", False),
    "airbag": ("Система SRS / подушки безопасности", "подушк", "", False),
    "chassis": ("Силовая структура кузова", "кузов", "", False),
    "brakes": ("Тормозная система", "тормоз", "", False),
    "steering": ("Рулевое управление", "рулев", "", False),
    "door": ("Боковая дверь (ряд не указан)", "двер", "", True),
    "window": ("Боковое стекло (ряд не указан)", "стекл", "", True),
    "bumper": ("Бампер (расположение не указано)", "бампер", "", False),
    "wheel": ("Колесо (ось не указана)", "колес", "", True),
}
KINDS = {
    "dent": "Вмятина",
    "scratch": "Царапина",
    "crack": "Трещина",
    "glass shatter": "Разбитое стекло",
    "lamp broken": "Повреждение оптики",
}
GLASS = {"back-window", "front-window", "back-windshield", "windshield", "window"}
LAMPS = {"headlight", "tail-light"}
PANELS = {
    "hood",
    "fender",
    "quarter-panel",
    "front-door",
    "back-door",
    "door",
    "roof",
    "trunk",
    "rocker-panel",
}
BUMPERS = {"front-bumper", "back-bumper", "bumper"}
MECHANICAL = {
    "clutch",
    "engine",
    "gearbox",
    "suspension",
    "radiator",
    "cooling-system",
    "ac-radiator",
    "airbag",
    "chassis",
    "brakes",
    "steering",
}
OPERATIONS = {
    "diagnostic": ("Диагностика", "диагностик"),
    "body": ("Кузовной ремонт", "ремонт"),
    "paint": ("Подготовка и покраска", "покраск"),
    "plastic": ("Ремонт пластика", "ремонт"),
    "install": ("Снятие / установка или замена", "замен"),
    "polish": ("Полировка", "полиров"),
    "pdr": ("Удаление вмятины без покраски", "вмятин"),
}


def normalized(value):
    return re.sub(r"[^\w]+", "-", str(value or "").casefold()).strip("-")


def num_ratio(value):
    if (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and 0 <= value <= 1
    ):
        return float(value)
    return None


def advice(part, kinds, ratio, notes, replace_requested=False):
    if notes:
        return "", [], "Требуется уточнение: " + "; ".join(notes) + "."
    if part in MECHANICAL:
        if part in {"engine", "suspension", "radiator", "cooling-system"}:
            return (
                "repair",
                ["diagnostic"],
                "По описанию есть неисправность. Только диагностика; ремонт или замена и их стоимость не установлены.",
            )
        return (
            "",
            [],
            "По описанию возможна неисправность. Нужна профильная диагностика; вид и цена ремонта неизвестны.",
        )
    if replace_requested and part in (
        PANELS | BUMPERS | GLASS | LAMPS | {"mirror", "grille"}
    ):
        ops = ["install", "paint"] if part in (PANELS | BUMPERS) else ["install"]
        return (
            "replace",
            ops,
            "В описании указана необходимость замены или отсутствие детали. Покраска кузовной детали предварительна; проверить комплектацию и состояние.",
        )
    if "deformed" in kinds or "broken" in kinds:
        return (
            "",
            [],
            "По описанию деформация или разрушение. Необходимо уточнить ремонтопригодность.",
        )
    kinds = kinds - {"damaged"}
    if part in GLASS and "glass shatter" in kinds:
        return (
            "replace",
            ["install"],
            "Разрушение стекла: предварительно рекомендована замена.",
        )
    if part in LAMPS and "lamp broken" in kinds:
        return (
            "replace",
            ["install"],
            "Повреждение оптики: предварительно замена; проверить корпус, крепления и возможность ремонта.",
        )
    if not kinds:
        return "", [], "Тип повреждения не установлен. Нужен осмотр."
    if "glass shatter" in kinds or "lamp broken" in kinds:
        return (
            "",
            [],
            "Тип повреждения не согласуется с деталью. Проверьте сопоставление.",
        )
    if part in PANELS or part in BUMPERS:
        if "crack" in kinds:
            if part in BUMPERS:
                if ratio is not None and ratio >= 0.20:
                    return (
                        "",
                        [],
                        "Обширная трещина: сравнить ремонт пластика и замену, проверить крепления.",
                    )
                return (
                    "repair",
                    ["plastic", "paint"],
                    "Предварительно ремонт пластика и покраска; проверить материал и ремонтопригодность.",
                )
            return (
                "",
                [],
                "Трещина кузовной детали: необходим осмотр материала и конструкции.",
            )
        if "dent" in kinds:
            if part == "rocker-panel":
                return (
                    "",
                    [],
                    "Деформация порога: необходимо проверить силовые элементы.",
                )
            if ratio is not None and ratio >= 0.40:
                return "", [], "Обширная деформация: сравнить кузовной ремонт и замену."
            if part in BUMPERS:
                return (
                    "repair",
                    ["plastic", "paint"],
                    "Предварительно восстановление пластика и покраска; проверить крепления.",
                )
            return (
                "repair",
                ["body", "paint"],
                "Предварительно кузовной ремонт и покраска. PDR возможен при целом ЛКП и подходящей геометрии.",
            )
        if kinds == {"scratch"}:
            return (
                "repair",
                ["paint"],
                "Предварительно покраска. Если повреждён только лак, возможна полировка; глубина по маске не определяется.",
            )
    return "", [], "Нужен осмотр детали и подбор способа ремонта."


def recommend(report_text, photos):
    groups = {}

    def get(part, side=None):
        key = (part, side)
        if key not in groups:
            groups[key] = {
                "evidence": [],
                "kinds": set(),
                "ratios": [],
                "instances": defaultdict(set),
                "notes": set(),
            }
        return groups[key]

    negative_findings = []
    for finding in analyze(report_text):
        part = finding.part
        if finding.status in ("negative", "information"):
            # Statements of normal condition are not repair positions.
            if finding.status == "negative" and part:
                negative_findings.append(finding)
            continue
        if part is None:
            g = get("text:" + finding.evidence)
            g["evidence"].append("Описание: " + finding.evidence)
            g["notes"].add("деталь или связь повреждения с деталью не определена")
            continue
        side = finding.side if PARTS.get(part, ("", "", "", False))[3] else None
        g = get(part, side)
        g["evidence"].append("Описание: " + finding.evidence)
        if finding.status == "uncertain":
            g["notes"].add("описание не подтверждает конкретное повреждение")
        else:
            g["kinds"].update(finding.kinds)
            if finding.action == "replace":
                g["replace_requested"] = True
    for i, photo in enumerate(photos, 1):
        for d in photo.get("damages", []):
            kind = d.get("class_name")
            part = normalized(d.get("part_name"))
            if kind not in KINDS:
                continue
            coverage = num_ratio(d.get("part_coverage"))
            if (
                part not in PARTS
                or part in MECHANICAL
                or (coverage is not None and coverage < 0.50)
            ):
                part = "unknown"
            g = get(part)
            g["kinds"].add(kind)
            ratio = num_ratio(d.get("damage_ratio")) if part != "unknown" else None
            label = f"Фото {i}: {KINDS[kind]}" + (
                f" ({ratio:.1%} видимой площади детали)" if ratio is not None else ""
            )
            g["evidence"].append(label)
            if ratio is not None:
                g["ratios"].append(ratio)
            if d.get("part_instance") is not None:
                g["instances"][i].add(str(d["part_instance"]))
            if part == "unknown":
                g["notes"].add("деталь не определена надёжно")
    # Do not silently assign a visual observation to a left/right part from text.
    # If textual and visual evidence could duplicate one another, keep them in
    # one review group unless there are two explicit sides to preserve.
    for (part, side), g in list(groups.items()):
        if side is not None or part not in PARTS or not PARTS[part][3]:
            continue
        matches = [k for k in groups if k[0] == part and k[1] is not None]
        if len(matches) == 1 and not any(len(s) > 1 for s in g["instances"].values()):
            dest = groups[matches[0]]
            dest["evidence"] += g["evidence"]
            dest["kinds"].update(g["kinds"])
            dest["ratios"] += g["ratios"]
            dest["notes"].update(g["notes"])
            dest["replace_requested"] = bool(
                dest.get("replace_requested") or g.get("replace_requested")
            )
            dest["notes"].add("совпадение стороны на фото и в описании не подтверждено")
            del groups[(part, side)]
        else:
            g["notes"].add("уточнить сторону и число деталей")
            if matches:
                g["notes"].add("возможный дубль позиций из описания")
    # An unpositioned text door/window/bumper/wheel can overlap a specific class.
    for generic, specific in {
        "door": {"front-door", "back-door"},
        "window": {"front-window", "back-window"},
        "bumper": BUMPERS - {"bumper"},
        "wheel": {"front-wheel", "back-wheel"},
    }.items():
        if any(k[0] in specific for k in groups):
            for k, g in groups.items():
                if k[0] == generic:
                    g["notes"].add("возможный дубль более конкретной детали")
    # Same cooling-system diagnostic must not be charged twice.
    if ("radiator", None) in groups and ("cooling-system", None) in groups:
        dest = groups[("cooling-system", None)]
        src = groups.pop(("radiator", None))
        dest["evidence"] += src["evidence"]
        dest["kinds"].update(src["kinds"])
        dest["notes"].update(src["notes"])
    for finding in negative_findings:
        for (part, side), g in groups.items():
            if part == finding.part and (
                not side or not finding.side or side == finding.side
            ):
                g["evidence"].append("Описание: " + finding.evidence)
                g["notes"].add(
                    "описание отрицает повреждение; требуется сверка с другими данными"
                )
    rows = []
    for (part, side), g in groups.items():
        name, term, slug, paired = PARTS.get(
            part,
            (
                part[5:] if part.startswith("text:") else "Деталь не определена",
                "",
                "",
                False,
            ),
        )
        if side:
            name += " · " + ("слева" if side == "left" else "справа")
        elif paired:
            name += " · сторона не определена"
        if any(len(s) > 1 for s in g["instances"].values()):
            g["notes"].add("на одном фото несколько деталей одного класса")
        ratio = max(g["ratios"], default=None)
        # Unknown side alone does not prevent a suggestion, but does prevent
        # automatic inclusion in the priced estimate (frontend confirmation).
        side_review = (
            "совпадение стороны на фото и в описании не подтверждено" in g["notes"]
        )
        notes = sorted(
            g["notes"]
            - {
                "уточнить сторону и число деталей",
                "совпадение стороны на фото и в описании не подтверждено",
            }
        )
        action, ops, reason = advice(
            part, g["kinds"], ratio, notes, g.get("replace_requested", False)
        )
        if side_review:
            reason += " Совпадение стороны на фото и в описании не подтверждено."
        if paired and not side:
            reason += " Сторона и количество деталей требуют подтверждения."
        level = (
            None
            if ratio is None
            else (
                "Небольшой"
                if ratio < 0.05
                else (
                    "Средний"
                    if ratio < 0.20
                    else "Большой" if ratio < 0.40 else "Обширный"
                )
            )
        )
        rows.append(
            dict(
                part_code=part if part in PARTS else None,
                name=name,
                term=term,
                slug=slug,
                evidence=list(dict.fromkeys(g["evidence"])),
                action=action,
                operations=[
                    dict(code=o, label=OPERATIONS[o][0], term=term or OPERATIONS[o][1])
                    for o in ops
                ],
                reason=reason,
                damage_ratio=ratio,
                scale=level,
                requires_confirmation=bool(paired and not side)
                or not action
                or part in MECHANICAL
                or side_review
                or any(e.startswith("Описание:") for e in g["evidence"]),
                damage_types=sorted(g["kinds"]),
                unresolved_repair=part in MECHANICAL,
                sources=sorted(
                    {
                        "NLP" if e.startswith("Описание:") else "YOLO"
                        for e in g["evidence"]
                    }
                ),
            )
        )
    return rows
