"""Synthetic browser fixtures only. Never imported by production frontend."""

DEMO = False
PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jf5kAAAAASUVORK5CYII="


def damage(part, kind, confidence=0.95):
    return dict(
        part_name=part,
        class_name=kind,
        confidence=confidence,
        part_coverage=0.8,
        polygon=[[10, 10], [50, 10], [50, 50]],
        damage_ratio=0.1,
    )


def row(
    part,
    name,
    kinds,
    action="repair",
    review=False,
    photo=1,
    price=100,
    price_kind="listed",
    sources=None,
    evidence=None,
):
    return dict(
        part_code=part,
        name=name,
        term=name,
        action=action,
        requires_confirmation=review,
        sources=sources or ["YOLO"],
        evidence=evidence or [f"Фото {photo}: тест"],
        damage_types=kinds,
        operations=(
            [
                dict(
                    code="paint",
                    label="Тестовая работа",
                    term=name,
                    chosen=0,
                    tariffs=[
                        dict(
                            currency="BYN",
                            price_min=price,
                            price_kind=price_kind,
                            checked_on="2026-12-09",
                            provider="СТО А (демо)",
                        )
                    ],
                )
            ]
            if price is not None
            else []
        ),
    )


REPORT = dict(
    lot="100001",
    title="Тестовый автомобиль (демо)",
    damage_report="Front bumper missing",
    market=dict(
        model="Test",
        count=3,
        median_byn=10000,
        offers=[
            dict(
                title="Тестовый аналог",
                price_byn=10000,
                url="https://cars.av.by/test/1",
            )
        ],
    ),
    photos=[
        dict(
            filename="test1.jpg",
            width=100,
            height=100,
            damages=[
                damage("hood", "dent"),
                damage("roof", "scratch"),
                damage("roof", "dent"),
            ],
        ),
        dict(filename="test2.jpg", width=100, height=100, damages=[]),
    ],
)
ROWS = [
    row("hood", "Капот", ["dent"], price=100, price_kind="from"),
    row("roof", "Крыша", ["scratch", "dent"], price=300),
    row(
        "front-bumper",
        "Передний бампер",
        ["missing"],
        "replace",
        True,
        price=None,
        sources=["NLP"],
        evidence=["Описание: Front bumper missing", "Описание: invented"],
    ),
    row(None, "Деталь не определена", [], review=True, price=None, action=""),
]
# Tests for future price adapters use deliberately synthetic values, not real tariffs.
PRICES = dict(labor=70, part=30, listing=4000, rate=4)

# Alternative service tariffs for testing only; DEMO is never imported by the application.
TARIFFS = [
    dict(
        currency="BYN",
        price_kind="listed",
        price_min=35,
        checked_on="2026-12-09",
        provider="СТО А (демо)",
    ),
    dict(
        currency="BYN",
        price_kind="from",
        price_min=50,
        checked_on="2026-12-08",
        provider="СТО Б (демо)",
    ),
]
