from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageDraw
from torch.utils.data import DataLoader
from tqdm import tqdm

from matrix_gen.data import IMAGE_SIZE, SyntheticShapesDataset, encode_prompt
from matrix_gen.model import TinyCoordinateGenerator, count_parameters


PREVIEW_PROMPTS = [
    "a medium blue circle at the center on a cream background flat illustration",
    "a large yellow star at the upper on a midnight background flat illustration",
    "a small pink heart at the center on a sky background flat illustration",
    "a medium green tree at the lower on a peach background flat illustration",
    "a large orange house at the center on a lavender background flat illustration",
    "a medium red car at the left on a mint background flat illustration",
    "a small white cloud at the upper on a gray background flat illustration",
    "a large purple flower at the center on a sand background flat illustration",
]


def make_coordinate_grid(device: torch.device):
    axis = torch.linspace(-1.0, 1.0, IMAGE_SIZE, device=device)
    yy, xx = torch.meshgrid(axis, axis, indexing="ij")
    return torch.stack((xx, yy), dim=-1).reshape(-1, 2)


@torch.no_grad()
def render_preview(model, device, output_path: Path, step: int):
    model.eval()
    coordinates = make_coordinate_grid(device)
    tile = 112
    canvas = Image.new("RGB", (tile * 4, tile * 2), (27, 29, 37))
    draw = ImageDraw.Draw(canvas)
    for index, prompt in enumerate(PREVIEW_PROMPTS):
        tokens = encode_prompt(prompt).to(device).unsqueeze(0)
        pixels = model(tokens, coordinates)[0]
        pixels = ((pixels.clamp(-1, 1) + 1) * 127.5).byte()
        array = pixels.reshape(IMAGE_SIZE, IMAGE_SIZE, 3).cpu().numpy()
        image = Image.fromarray(array).resize((96, 96), Image.Resampling.NEAREST)
        x, y = (index % 4) * tile + 8, (index // 4) * tile + 4
        canvas.paste(image, (x, y))
        draw.text((x, y + 97), prompt.split(" background")[0][:16], fill=(235, 235, 240))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Train tiny MATRIX GEN from scratch on simple 32x32 icon captions."
    )
    parser.add_argument("--steps", type=int, default=4000)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--pixels-per-image", type=int, default=96)
    parser.add_argument("--dataset-size", type=int, default=20_000)
    parser.add_argument("--learning-rate", type=float, default=8e-4)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--save-every", type=int, default=250)
    parser.add_argument("--output", type=Path, default=Path("checkpoints/matrix-gen-tiny-0.2"))
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def main():
    args = parse_args()
    if min(args.steps, args.batch_size, args.pixels_per_image, args.dataset_size, args.save_every) < 1:
        raise ValueError("Training counts must all be positive.")
    if args.pixels_per_image > IMAGE_SIZE * IMAGE_SIZE:
        raise ValueError(f"pixels-per-image cannot exceed {IMAGE_SIZE * IMAGE_SIZE}.")
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)
        torch.backends.cuda.matmul.allow_tf32 = True

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    torch.set_num_threads(min(4, torch.get_num_threads()))
    print(f"Device: {device}")
    if device.type == "cpu":
        print("CPU mode: use --batch-size 16 --pixels-per-image 32 --workers 0 for a small test.")

    dataset = SyntheticShapesDataset(length=args.dataset_size, seed=args.seed)
    loader = DataLoader(
        dataset,
        batch_size=args.batch_size,
        shuffle=True,
        drop_last=True,
        num_workers=args.workers,
        pin_memory=(device.type == "cuda"),
        persistent_workers=(args.workers > 0),
    )
    iterator = iter(loader)
    model = TinyCoordinateGenerator().to(device)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=args.learning_rate, betas=(0.9, 0.99), weight_decay=1e-5
    )
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.steps)
    all_coordinates = make_coordinate_grid(device)
    parameter_count = count_parameters(model)
    print(f"Trainable parameters: {parameter_count:,}")
    print(f"Image size: {IMAGE_SIZE}x{IMAGE_SIZE}")
    print(f"Training pairs: {len(dataset):,}")
    print(f"Pixels sampled per image per step: {args.pixels_per_image}")
    print("Generation: one forward pass per image (no diffusion steps).")

    args.output.mkdir(parents=True, exist_ok=True)
    recent_losses: list[float] = []
    progress = tqdm(range(1, args.steps + 1), desc="Training tiny MATRIX GEN")
    for step in progress:
        try:
            images, tokens = next(iterator)
        except StopIteration:
            iterator = iter(loader)
            images, tokens = next(iterator)
        images = images.to(device, non_blocking=True)
        tokens = tokens.to(device, non_blocking=True)

        pixel_ids = torch.randperm(IMAGE_SIZE * IMAGE_SIZE, device=device)[:args.pixels_per_image]
        coordinates = all_coordinates.index_select(0, pixel_ids)
        target = images.permute(0, 2, 3, 1).reshape(images.shape[0], -1, 3)
        target = target.index_select(1, pixel_ids)

        optimizer.zero_grad(set_to_none=True)
        predicted = model(tokens, coordinates)
        loss = F.mse_loss(predicted, target)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        scheduler.step()

        recent_losses.append(float(loss.detach()))
        if step % 25 == 0:
            progress.set_postfix(loss=f"{sum(recent_losses[-25:]) / min(25, len(recent_losses)):.5f}")

        if step % args.save_every == 0 or step == args.steps:
            recent_loss = sum(recent_losses[-min(100, len(recent_losses)):]) / min(100, len(recent_losses))
            checkpoint = {
                "model": model.state_dict(),
                "step": step,
                "vocab": __import__("matrix_gen.data", fromlist=["VOCAB"]).VOCAB,
                "model_config": {
                    "vocab_size": len(__import__("matrix_gen.data", fromlist=["VOCAB"]).VOCAB),
                    "embedding_dim": 16, "text_dim": 16, "hidden_dim": 48, "fourier_bands": 4,
                },
                "training_config": {
                    "steps": args.steps, "batch_size": args.batch_size,
                    "pixels_per_image": args.pixels_per_image, "dataset_size": args.dataset_size,
                    "learning_rate": args.learning_rate, "seed": args.seed,
                    "image_size": IMAGE_SIZE,
                },
                "metrics": {"recent_mse": recent_loss},
                "parameter_count": parameter_count,
            }
            torch.save(checkpoint, args.output / "latest.pt")
            (args.output / "training.json").write_text(json.dumps({
                "step": step, "recent_mse": recent_loss, "parameters": parameter_count,
                "device": str(device), "image_size": IMAGE_SIZE,
                "architecture": "tiny-coordinate-mlp-v1",
            }, indent=2), encoding="utf-8")
            render_preview(model, device, args.output / f"preview-{step:07d}.png", step)
            print(f"\nSaved checkpoint and preview at step {step:,}.")

    print(f"Training finished. Checkpoint: {args.output / 'latest.pt'}")


if __name__ == "__main__":
    main()
