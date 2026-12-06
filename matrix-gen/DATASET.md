# MATRIX GEN synthetic training data

MATRIX GEN 0.1 does not download third-party images. Each training sample is rendered locally by `matrix_gen/data.py` using Pillow drawing primitives and an explicit caption generated from the same sample specification.

The procedurally rendered examples contain one icon, a solid background, one foreground color, a size and a coarse position. The current vocabulary and renderer are intentionally limited.

This avoids untracked dataset licenses and makes the first baseline deterministic from a seed. It also means the model can only be expected to learn the visual grammar represented by this renderer. It is not a substitute for a diverse, human-created image-caption dataset.

No user uploads are used, and generated samples are not transmitted to a hosted service by the training code.
