# MATRIX GEN Tiny 0.2

MATRIX GEN is an experimental, genuinely small text-to-image model trained from random initialization. The first target is **32×32 flat icons and simple illustrations**, not photorealism or arbitrary scenes.

## Why this model is tiny
The previous 1.98M-parameter diffusion U-Net has been replaced. Tiny 0.2 uses:
- A 16-dimensional trainable word embedding + 16-unit GRU.
- A coordinate-conditioned pixel MLP with 48 hidden units.
- 32×32 RGB images and a small Fourier coordinate encoding.
- One model forward pass to generate the complete image. No diffusion loop, pretrained model, external inference API or image service.

The architecture is designed to stay below **20,000 trainable parameters** (verified by the included test). It will normally be around 9,000 parameters, depending on the vocabulary. Run `python -c "from matrix_gen.model import *; from matrix_gen.data import VOCAB; m=TinyCoordinateGenerator(vocab_size=len(VOCAB)); print(count_parameters(m))"` to see the exact count.

## Important limitation
Tiny does not automatically mean good. This model is intended to learn a narrow grammar of flat objects, colors, sizes, positions and backgrounds. It will not draw arbitrary detailed scenes. It is deterministic: the same prompt produces the same image.

## Train in Google Colab
1. Open [the Colab training notebook](https://colab.research.google.com/github/aminmiami97-source/MATRIX-LABS/blob/main/matrix-gen/colab_train.ipynb).
2. Select Runtime → Change runtime type → **GPU** (T4 when available).
3. Run all cells. The notebook stops with an explanatory message if CUDA is unavailable, rather than silently starting a very slow CPU run.
4. The starter config trains for 4,000 steps and saves checkpoints/previews to Google Drive.

## Train locally
Python 3.10+:
```bash
pip install -r requirements.txt
python train.py --steps 4000 --batch-size 64 --pixels-per-image 96
```
On CPU, start with a small test:
```bash
python train.py --steps 10 --batch-size 8 --pixels-per-image 32 --dataset-size 128 --workers 0 --save-every 10
```
The full training run is intended for a GPU.

## Generate
After training:
```bash
python generate.py "a medium blue circle at the center on a cream background flat illustration"
python demo.py
```
Generation predicts the 1,024 RGB pixels in one forward pass, then optionally enlarges the 32×32 result using nearest-neighbor scaling.

## Prompt vocabulary
Objects: circle, square, triangle, star, heart, house, tree, sun, moon, flower, cloud, car.
Sizes: small, medium, large.
Positions: center, upper, lower, left, right.
Colors: red, orange, yellow, green, teal, blue, purple, pink, white, brown, navy, coral.
Backgrounds: cream, sky, lavender, mint, peach, gray, midnight, white, sand.

Example: `a medium blue circle at the center on a cream background flat illustration`

## Files
- `matrix_gen/data.py`: deterministic procedural training data and prompt vocabulary.
- `matrix_gen/model.py`: tiny prompt encoder and coordinate generator.
- `train.py`: sampled-pixel supervised training and preview checkpoints.
- `generate.py`: single-pass command-line inference.
- `demo.py`: local Gradio interface.
- `colab_train.ipynb`: Colab GPU training notebook.
- `tests/test_model.py`: parameter-budget, output and optimizer smoke tests.

## Dataset provenance
All training images are generated locally from geometric drawing primitives and paired with captions produced from the same object specification. No third-party image dataset or user-uploaded images are used.

## License
MIT. See LICENSE.
