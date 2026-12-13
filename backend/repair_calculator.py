"""Conservative tariff matching for the current Minsk price catalogue.

No price constants: all amounts are read from PostgreSQL.
"""

from collections import defaultdict
from decimal import Decimal, InvalidOperation

RULES = {}


def register(parts, code, category, name):
    for part in parts.split():
        RULES[(part, code)] = (category, name)


for parts, name in [
    ("front-bumper back-bumper bumper", "Бампера"),
    ("front-door back-door door", "Двери"),
    ("fender", "Крылья"),
    ("hood", "Крышка капота"),
    ("roof", "Крыша"),
    ("trunk", "Крышка багажника"),
    ("rocker-panel", "Пороги"),
]:
    register(parts, "paint", "Покраска автомобиля", name)

register("front-bumper", "plastic", "Ремонт бамперов", "Ремонт переднего бампера")
register("back-bumper", "plastic", "Ремонт бамперов", "Ремонт заднего бампера")

for parts, name in [
    ("front-bumper back-bumper bumper", "Замена бампера"),
    ("hood", "Замена капота"),
    ("fender", "Замена крыла"),
    ("mirror", "Замена зеркала"),
]:
    register(parts, "install", "Кузовные работы", name)

register("headlight", "install", "Автоэлектрика", "Замена основной фара")
register("tail-light", "install", "Автоэлектрика", "Замена заднего фонаря")
register("grille", "install", "Система охлаждения", "Замена решетки радиатора")

# The same generic service is applicable to both front and rear side windows.
register("windshield", "install", "Автостекла", "Замена лобового стекла")
register("back-windshield", "install", "Автостекла", "Замена заднего стекла")
register(
    "front-window back-window window", "install", "Автостекла", "Замена бокового стекла"
)

# Existing API fetches exactly one category/name pair per operation.
# Generic references remain explicitly generic, not fabricated panel prices.
register("hood", "body", "Кузовные работы", "Рихтовка капота")
register("front-door back-door door", "body", "Кузовные работы", "Рихтовка двери")
register(
    "fender quarter-panel roof trunk", "body", "Кузовные работы", "Рихтовка элемента"
)
register("quarter-panel", "paint", "Покраска автомобиля", "Покраска заднего крыла")
register("mirror", "paint", "Покраска автомобиля", "Покраска зеркала")
register("bumper", "plastic", "Ремонт бамперов", "Ремонт бампера")
for parts, name in [
    ("front-door back-door door", "Замена двери"),
    ("quarter-panel", "Замена заднего крыла"),
    ("trunk", "Замена крышки багажника"),
    ("rocker-panel", "Замена порога"),
]:
    register(parts, "install", "Кузовные работы", name)
register(
    "hood fender quarter-panel roof trunk front-door back-door door rocker-panel front-bumper back-bumper bumper mirror",
    "polish",
    "Полировка",
    "Полировка одного элемента",
)


# Verified exact category/name pairs in the supplied PostgreSQL CSV.
register("engine", "diagnostic", "Диагностика", "Диагностика двигателя")
register(
    "suspension",
    "diagnostic",
    "Диагностика автомобиля",
    "Диагностика подвески в Минске",
)
register(
    "radiator cooling-system",
    "diagnostic",
    "Диагностика автомобиля",
    "Диагностика системы охлаждения",
)


def number(value):
    try:
        n = Decimal(str(value))
        return n if n.is_finite() and n >= 0 else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def valid(row):
    lo = number(row.get("price_min"))
    hi = number(row.get("price_max"))
    kind = row.get("price_kind")
    return (
        row.get("currency") == "BYN"
        and lo is not None
        and kind in ("from", "range", "listed")
        and (kind != "range" or (hi is not None and hi >= lo))
        and (kind != "listed" or hi is None or hi == lo)
        and not str(row.get("unit_note") or "").strip()
        and row.get("city", "Минск") == "Минск"
    )


def match_tariff(part, code, rows):
    rule = RULES.get((part, code))
    if not rule:
        return dict(
            tariffs=[],
            chosen=-1,
            note="Нет проверенного соответствия для этой операции. Стоимость неизвестна.",
        )
    candidates = []
    seen = set()
    for r in rows:
        if (r.get("category"), r.get("operation_name")) != rule or not valid(r):
            continue
        key = (
            r.get("provider"),
            r.get("source_url"),
            r.get("price_kind"),
            number(r.get("price_min")),
            number(r.get("price_max")),
        )
        if key in seen:
            continue
        seen.add(key)
        candidates.append(dict(r))
    if not candidates:
        return dict(
            tariffs=[],
            chosen=-1,
            note="Подходящего тарифа в базе нет. Цена не включена.",
        )
    # Compare only homogeneous starting prices from distinct providers.
    # Multiple prices from one provider may denote different service variants.
    if len(candidates) > 1:
        providers = [
            str(r.get("provider") or "").strip().casefold() for r in candidates
        ]
        if (
            all(providers)
            and len(set(providers)) == len(providers)
            and all(r["price_kind"] == "from" for r in candidates)
        ):
            candidates.sort(
                key=lambda r: (
                    number(r["price_min"]),
                    str(r["provider"]),
                    str(r.get("source_url") or ""),
                )
            )
            note = (
                "Автоподбор: минимальный опубликованный тариф «от» среди "
                + str(len(candidates))
                + " СТО. "
            )
        else:
            return dict(
                tariffs=candidates,
                chosen=-1,
                note="Состав или тип нескольких тарифов неоднозначен. Стоимость не включена до уточнения.",
            )
    else:
        note = "Автоподбор: "
    tariff = candidates[0]
    note += str(tariff.get("provider") or "СТО") + ". "
    if tariff["price_kind"] == "from":
        note += "Только нижняя граница. "
    elif tariff["price_kind"] == "range":
        note += "Диапазон источника; в известную сумму включена нижняя граница. "
    else:
        note += "Указанная цена источника. "
    if rule[1] == "Рихтовка элемента":
        note += "Общий тариф на рихтовку элемента, не цена конкретной детали. "
    if tariff.get("source_url") == "https://monoauto.by/services/avtokonstruktiv":
        note += (
            "Справочная цена из прайса от 05.10.2023; актуальность не подтверждена. "
        )
    if tariff.get("source_url") == "https://avtomonstr.by/body-repair":
        note += "Цена из поискового индекса; полный прайс не удалось открыть. Требует проверки. "
    note += "Проверь единицу, материалы и состав работ."
    return dict(tariffs=candidates, chosen=0, note=note)


def enrich(rows, tariffs):
    for row in rows:
        for op in row.get("operations", []):
            op.update(match_tariff(row.get("part_code"), op.get("code"), tariffs))
    return rows
