"""Lazy, local-only DistilBERT inference. Offsets refer to the original input."""

from config import MODELS_DIR
from functools import lru_cache
from threading import RLock
import logging
import os
import re

MODEL_DIR = MODELS_DIR / "autoinspect_ner_v3"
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
LOCK = RLock()
log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def load_model():
    import torch
    from transformers import AutoTokenizer, AutoModelForTokenClassification

    tokenizer = AutoTokenizer.from_pretrained(
        str(MODEL_DIR), local_files_only=True, use_fast=True
    )
    model = AutoModelForTokenClassification.from_pretrained(
        str(MODEL_DIR), local_files_only=True
    )
    expected = {"O"} | {f"{p}-{l}" for p in ("B", "I") for l in LABELS}
    if set(model.config.id2label.values()) != expected:
        raise ValueError("Несовместимые BIO-метки модели")
    if not tokenizer.is_fast:
        raise ValueError("Необходим fast tokenizer")
    model.to("cpu").eval()
    return torch, tokenizer, model


def decode(text, offsets, tags, scores):
    entities = []
    current = None

    def flush():
        nonlocal current
        if current:
            a, b = current["start"], current["end"]
            current["text"] = text[a:b]
            values = current.pop("scores")
            current["confidence"] = round(sum(values) / len(values), 4)
            entities.append(current)
            current = None

    for (a, b), tag, score in zip(offsets, tags, scores):
        if a == b:
            continue
        if tag.startswith("B-"):
            flush()
            current = {"start": a, "end": b, "label": tag[2:], "scores": [score]}
        elif tag.startswith("I-") and current and current["label"] == tag[2:]:
            current["end"] = b
            current["scores"].append(score)
        else:
            flush()
    flush()
    return entities


def segments(text):
    # Copart-style lines and semicolon-delimited fields are natural boundaries.
    # Do not split ordinary sentences at commas (negation may span a list).
    for match in re.finditer(r"[^\n;]+", text):
        if match.group().strip():
            yield match.start(), match.group()


@lru_cache(maxsize=16)
def _predict(text):
    torch, tok, model = load_model()
    result = []
    with torch.inference_mode():
        for base, segment in segments(text):
            enc = tok(
                segment,
                return_tensors="pt",
                return_offsets_mapping=True,
                truncation=True,
                max_length=512,
                stride=48,
                return_overflowing_tokens=True,
                padding=True,
            )
            offsets = enc.pop("offset_mapping").tolist()
            enc.pop("overflow_to_sample_mapping", None)
            for i, ofs in enumerate(offsets):
                inputs = {k: v[i : i + 1] for k, v in enc.items()}
                prob = torch.softmax(model(**inputs).logits[0], dim=-1)
                scores, ids = prob.max(dim=-1)
                for entity in decode(
                    segment,
                    ofs,
                    [model.config.id2label[j] for j in ids.tolist()],
                    scores.tolist(),
                ):
                    entity["start"] += base
                    entity["end"] += base
                    result.append(entity)
    # Windows overlap. Retain the longest/highest-confidence overlapping span,
    # without duplicating entities in the UI.
    accepted = []
    for item in sorted(
        result, key=lambda e: (-(e["end"] - e["start"]), -e["confidence"], e["start"])
    ):
        if not any(
            item["start"] < x["end"] and item["end"] > x["start"] for x in accepted
        ):
            accepted.append(item)
    return tuple(sorted(accepted, key=lambda e: e["start"]))


def infer(text):
    if not text.strip():
        return {"mode": "empty", "message": "Описание отсутствует.", "entities": []}
    if os.getenv("AUTOINSPECT_NLP_RULES_ONLY") == "1":
        return {
            "mode": "rules",
            "message": "Режим правил включён вручную.",
            "entities": [],
        }
    if not (MODEL_DIR / "config.json").is_file():
        return {
            "mode": "rules",
            "message": "Веса V3 не найдены. Использованы словари и правила.",
            "entities": [],
        }
    try:
        with LOCK:
            return {
                "mode": "hybrid",
                "message": "DistilBERT V3 + словари и правила",
                "entities": [dict(e) for e in _predict(text)],
            }
    except Exception:
        log.exception("Local NER unavailable")
        return {
            "mode": "rules",
            "message": "V3 не удалось загрузить или выполнить. Использованы правила; подробности в журнале сервера.",
            "entities": [],
        }
