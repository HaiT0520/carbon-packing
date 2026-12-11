---
title: PhysBrain 1.5-8B
emoji: 🦾
colorFrom: indigo
colorTo: blue
sdk: gradio
sdk_version: 6.26.0
app_file: app.py
short_description: Embodied spatial reasoning, pointing and arm traces
python_version: "3.12"
startup_duration_timeout: 1h
---

# PhysBrain 1.5-8B

Demo for [DeepCybo/PhysBrain1.5-8B](https://huggingface.co/DeepCybo/PhysBrain1.5-8B),
an embodied vision-language model built on Qwen3-VL-8B-Instruct.

Three modes:

- **Spatial Q&A** — open-ended embodied questions about a scene.
- **Point / affordance** — referring expressions and free-space queries; points are
  overlaid on the image.
- **Manipulation trace** — the 2D trajectory a robot arm should follow to complete a task.

Point / trajectory prompting follows the authors' evaluation harness
([EmbodiedEvalKit](https://github.com/pickxiguapi/EmbodiedEvalKit), MIT): the model is asked for
`[{"point_2d": [x, y]}]` and coordinates are decoded from a 0–1000 normalised canvas.

The checkpoint also predicts action-chunk tokens and future-state VQ tokens; decoding
those requires the action codebook / VQ image decoder, which are not published, so this
demo exposes the embodied-understanding capabilities.

Example scenes come from [BAAI/RefSpatial-Bench](https://huggingface.co/datasets/BAAI/RefSpatial-Bench)
(Apache-2.0) and [lerobot/svla_so101_pickplace](https://huggingface.co/datasets/lerobot/svla_so101_pickplace)
(Apache-2.0).
