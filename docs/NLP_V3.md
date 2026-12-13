# NLP AutoInspect AI

Multilingual DistilBERT V3: token classification, 9 классов NER (PART, LOCATION, DAMAGE, SEVERITY, ACTION, NEGATION, UNCERTAINTY, CONDITION, HISTORY), русский и английский. Локальная загрузка модели на CPU из `models/autoinspect_ner_v3/`. Если модель отсутствует или не загружается, используется режим правил с диагностическим сообщением.

По результатам предыдущего эксперимента на валидационной выборке из 28 реальных текстов: F1 V1 0.5070, V2 0.5775, V3 0.6115; V3 Precision 0.6489, Recall 0.5782. Это ранее полученные метрики, не результат проверки Docker. Валидация небольшая, итоговый Test и независимая оценка на площадках требуют проверки.

`backend/nlp_runtime.py` — инференс; `backend/nlp_rules.py` и `backend/nlp_analyzer.py` — словари, постобработка; `backend/repair_advisor.py` — объединение с результатами анализа фото.

Обучение выполняется отдельно, в Colab. Исходные ноутбуки необходимо перенести из локального проекта в `ml/notebooks/`. См. `models/README.md` и корневой README.
