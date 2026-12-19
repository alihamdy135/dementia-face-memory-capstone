# Training and experiments

This folder is reserved for model-training or fine-tuning notebooks and related experiments.

## Current status

The current Memora recognition pipeline uses pretrained YuNet and SFace weights. It does not train or fine-tune those weights. Adding a person's images enrolls embeddings in the private gallery; it does not train the model. The benchmark evaluates the pretrained pipeline and is not a training run.

There are no model-training notebooks in this repository yet. Use `notebooks/` for future experiments, and document each notebook's data source, license, consent, preprocessing, split strategy, model/checkpoint, and evaluation protocol. Keep raw face images, private manifests, and identity-level outputs out of GitHub.
