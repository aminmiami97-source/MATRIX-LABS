from __future__ import annotations

import argparse
import copy
import json
import math
import random
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw
from torch.utils.data import DataLoader
from tqdm import tqdm

from matrix_gen.data import SyntheticShapesDataset
from matrix_gen.diffusion import GaussianDiffusion
from matrix_gen.model import TinyTextUNet, count_parameters


PROMPTS = [
    "a medium blue circle at the center on a cream background flat illustration",
    "a large yellow star at the upper on a midnight background flat illustration",
    "a small pink heart at the center on a sky background flat illustration",
    "a medium green tree at the lower on a peach background flat illustration",
    "a large orange house at the center on a lavender background flat illustration",
    "a medium red car at the left on a mint background flat illustration",
    "a small white cloud at the upper on a blue background flat illustration",
    "a large purple flower at the center on a sand background flat illustration",
]


def save_preview(images: torch.Tensor, prompts: list[str], path: Path):
    images = ((images.detach().cpu().clamp(-1, 1) + 1) * 127.5).byte().permute(0, 2, 3, 1).numpy()
    tile = 80
    canvas = Image.new("RGB", (tile * 4, tile * math.ceil(len(images) / 4)), (28, 30, 38))
    draw = ImageDraw.Draw(canvas)
    for index, array in enumerate(images):
        image = Image.fromarray(array).resize((64, 64), Image.Resampling.NEAREST)
        x, y = (index % 4) * tile + 8, (index // 4) * tile + 4
        canvas.paste(image, (x, y))
        draw.text((x, y + 64), prompts[index][:16], fill=(235, 235, 240))
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path)


class ModelEMA:
    def __init__(self, model: torch.nn.Module, decay: float = 0.995):
        self.decay = decay
        self.shadow = copy.deepcopy(model).eval()
        for parameter in self.shadow.parameters():
            parameter.requires_grad_(False)

    @torch.no_grad()
    def update(self, model: torch.nn.Module):
        source = model.state_dict()
        for key, value in self.shadow.state_dict().items():
            incoming = source[key].detach()
            if value.is_floating_point():
                value.mul_(self.decay).add_(incoming, alpha=1 - self.decay)
            else:
                value.copy_(incoming)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Train MATRIX GEN from scratch on procedurally generated icon/caption pairs."
    )
    parser.add_argument("--steps", type=int, default=15_000)
    parser.add_argument("--batch-size", type=int, default=96)
    parser.add_argument("--dataset-size", type=int, default=30_000)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--save-every", type=int, default=500)
    parser.add_argument("--output", type=Path, default=Path("checkpoints/matrix-gen-0.1"))
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def main():
    args = parse_args()
    if args.steps < 1 or args.batch_size < 1 or args.dataset_size < 1 or args.save_every < 1:
        raise ValueError("steps, batch-size, dataset-size and save-every must all be positive.")
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device}")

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
    model = TinyTextUNet().to(device)
    ema = ModelEMA(model)
    diffusion = GaussianDiffusion(timesteps=300, device=device)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=args.learning_rate, betas=(0.9, 0.99), weight_decay=1e-4
    )
    use_amp = device.type == "cuda"
    scaler = torch.cuda.amp.GradScaler(enabled=use_amp)
    parameter_count = count_parameters(model)
    print(f"Trainable parameters: {parameter_count:,}")
    print(f"Dataset: {len(dataset):,} deterministic synthetic prompt/image pairs")
    print(f"Mixed precision: {'enabled' if use_amp else 'disabled'}")

    args.output.mkdir(parents=True, exist_ok=True)
    progress = tqdm(range(1, args.steps + 1), desc="Training MATRIX GEN")
    losses = []
    for step in progress:
        try:
            images, tokens = next(iterator)
        except StopIteration:
            iterator = iter(loader)
            images, tokens = next(iterator)
        images = images.to(device, non_blocking=True)
        tokens = tokens.to(device, non_blocking=True)
        optimizer.zero_grad(set_to_none=True)

        with torch.autocast(device_type=device.type, dtype=torch.float16, enabled=use_amp):
            loss = diffusion.loss(model, images, tokens)
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        scaler.step(optimizer)
        scaler.update()
        ema.update(model)
        losses.append(float(loss.detach()))
        if step % 25 == 0:
            progress.set_postfix(loss=f"{sum(losses[-25:]) / min(25, len(losses)):.4f}")

        if step % args.save_every == 0 or step == args.steps:
            checkpoint = {
                "model": ema.shadow.state_dict(),
                "step": step,
                "vocab": __import__("matrix_gen.data", fromlist=["VOCAB"]).VOCAB,
                "model_config": {"vocab_size": len(__import__("matrix_gen.data", fromlist=["VOCAB"]).VOCAB),
                                 "base_channels": 48, "condition_dim": 128},
                "training_config": {
                    "steps": args.steps, "batch_size": args.batch_size,
                    "dataset_size": args.dataset_size, "learning_rate": args.learning_rate,
                    "seed": args.seed, "diffusion_timesteps": diffusion.timesteps,
                },
                "metrics": {"recent_loss": sum(losses[-min(100, len(losses)):]) / min(100, len(losses))},
                "parameter_count": parameter_count,
            }
            torch.save(checkpoint, args.output / "latest.pt")
            metadata = {
                "step": step,
                "recent_loss": checkpoint["metrics"]["recent_loss"],
                "parameters": parameter_count,
                "device": str(device),
                "image_size": 64,
                "dataset": "synthetic-icons-v1",
            }
            (args.output / "training.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

            ema.shadow.eval()
            preview_images = []
            for prompt_index, prompt in enumerate(PROMPTS):
                preview = diffusion.sample(
                    ema.shadow, prompt, steps=24, guidance=3.0, seed=step + prompt_index
                )[0].cpu()
                preview_images.append(preview)
            save_preview(
                torch.stack(preview_images), PROMPTS,
                args.output / f"preview-{step:07d}.png",
            )
            print(f"\nSaved checkpoint and preview at step {step:,}")

    print(f"Training finished. Checkpoint: {args.output / 'latest.pt'}")


if __name__ == "__main__":
    main()
