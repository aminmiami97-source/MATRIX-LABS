# MATRIX GEN Tiny 0.2 synthetic data

Training pairs are rendered locally by `matrix_gen/data.py` with Pillow drawing primitives and captions derived from the same sample specification. The renderer draws at 64×64 and downsamples to 32×32 for training.

Each example contains one icon, a solid background, a foreground color, a size and a coarse position. The vocabulary is intentionally limited to simple geometric and everyday objects.

This deterministic procedural dataset avoids external dataset downloads and untracked dataset licenses. It also limits what the model can learn: MATRIX GEN Tiny is an icon/flat-illustration experiment, not a general image generator.

No user uploads are used. The training scripts do not send images or prompts to a hosted inference service.
