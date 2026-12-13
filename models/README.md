# Model files (not tracked by Git)

Required YOLO files: `damage_yolo11n_seg.pt` and `car_parts_yolo11n_seg.pt`.
The local clean archive includes the available earlier copies of these two weights. Prefer your current validated copies if they differ.

For hybrid NLP, copy the complete `autoinspect_ner_v3/` directory from Google Drive:
`config.json`, model weights (e.g. `model.safetensors`), tokenizer files and other saved artifacts.
Without V3 the application falls back to rules; that is not a full ML demonstration.

Docker mounts this directory read-only. The build does not download the trained project models.
For GitHub, provide a separate download for the verified model files, only when redistribution is permitted.
