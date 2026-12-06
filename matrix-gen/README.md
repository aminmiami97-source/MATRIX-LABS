# MATRIX GEN 0.1

MATRIX GEN is an experimental, compact text-to-image diffusion model built with PyTorch from random initialization. Its first scope is deliberately narrow: **64×64 flat illustrations and simple icons**, not photorealistic images or arbitrary scenes.

## Model
- **1,984,659 trainable parameters** in the current architecture.
- Small conditional U-Net denoiser plus a trainable word-embedding/GRU prompt encoder.
- No pretrained image model, pretrained text encoder, remote inference API or image-generation service.
- 64×64 RGB pixel-space diffusion; classifier-free prompt dropout and EMA checkpointing.
- A procedural dataset generator creates labelled examples locally, so the first experiment has no external dataset downloads.

The model's weights are not included in Git. You must run training before generated images become meaningful. This is a research baseline, not a production-grade image model.

## Run locally
Python 3.10+ recommended. A CUDA GPU is strongly recommended for a full run.

```bash
pip install -r requirements.txt
python train.py --steps 15000 --batch-size 96
python generate.py "a medium blue circle at the center on a cream background flat illustration"
python demo.py
```

CPU pipeline smoke test:
```bash
python train.py --steps 1 --batch-size 2 --dataset-size 8 --workers 0 --save-every 1
```
The smoke test checks that training works; one step is not useful model training.

## Colab
1. Open `colab_train.ipynb` in Google Colab.
2. Select Runtime → Change runtime type → GPU (T4 when available).
3. Run each cell. It clones this folder, installs dependencies, trains, previews and copies the checkpoint to Drive.
4. GPU access and session duration depend on Colab availability and account limits; a free GPU is not guaranteed.

## Prompt vocabulary
Use short prompts with one object:
- Objects: circle, square, triangle, star, heart, house, tree, sun, moon, flower, cloud, car.
- Size: small, medium, large.
- Position: center, upper, lower, left, right.
- Colors: red, orange, yellow, green, teal, blue, purple, pink, white, brown, navy, coral.
- Backgrounds: cream, sky, lavender, mint, peach, gray, midnight, white, sand.

Example: `a medium blue circle at the center on a cream background flat illustration`

## Files
- `matrix_gen/data.py`: procedural image/caption dataset and tokenizer.
- `matrix_gen/model.py`: trainable prompt encoder and compact U-Net.
- `matrix_gen/diffusion.py`: noise schedule, training loss and sampler.
- `train.py`: training loop, EMA checkpoints and preview grids.
- `generate.py`: command-line inference.
- `demo.py`: local Gradio interface.
- `tests/test_model.py`: basic tensor-shape and loss checks.

## Limits and next steps
The synthetic renderer defines the whole training distribution. The first version should learn only its limited icon vocabulary and visual style. More complex illustrations require a carefully licensed real image-caption dataset, better text conditioning and substantially more compute. Evaluate saved preview grids against the same fixed prompts and seeds; do not judge quality from loss alone.

Supabase and Gmail are intentionally not in this training path: local training and inference do not need them. They can be considered later for user accounts, hosted galleries or release notifications.

## License
MIT. See LICENSE.
