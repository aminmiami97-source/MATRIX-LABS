from __future__ import annotations

import argparse
from pathlib import Path

import torch
from PIL import Image

from matrix_gen.data import encode_prompt, supported_prompt_guide
from matrix_gen.diffusion import GaussianDiffusion
from matrix_gen.model import TinyTextUNet


def main():
    parser = argparse.ArgumentParser(description="Generate a simple image with a trained MATRIX GEN checkpoint.")
    parser.add_argument("prompt", nargs="?", help="A simple icon prompt")
    parser.add_argument("--checkpoint", type=Path, default=Path("checkpoints/matrix-gen-0.1/latest.pt"))
    parser.add_argument("--output", type=Path, default=Path("matrix-gen-output.png"))
    parser.add_argument("--steps", type=int, default=80)
    parser.add_argument("--guidance", type=float, default=3.0)
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--guide", action="store_true")
    args = parser.parse_args()
    if args.guide:
        print(supported_prompt_guide())
        return
    if not args.prompt:
        parser.error("Please provide a prompt or use --guide.")
    if not args.checkpoint.exists():
        raise FileNotFoundError(
            f"Checkpoint not found: {args.checkpoint}. Run train.py or the Colab notebook first."
        )

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    checkpoint = torch.load(args.checkpoint, map_location=device, weights_only=False)
    model = TinyTextUNet(**checkpoint.get("model_config", {})).to(device)
    model.load_state_dict(checkpoint["model"])
    model.eval()
    diffusion = GaussianDiffusion(
        timesteps=checkpoint.get("training_config", {}).get("diffusion_timesteps", 300),
        device=device,
    )
    result = diffusion.sample(
        model, args.prompt, steps=args.steps, guidance=args.guidance, seed=args.seed
    )
    pixels = ((result[0].cpu().clamp(-1, 1) + 1) * 127.5).byte().permute(1, 2, 0).numpy()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(pixels).resize((256, 256), Image.Resampling.NEAREST).save(args.output)
    print(f"Saved: {args.output.resolve()}")
    print("Generated with MATRIX GEN experimental checkpoint.")


if __name__ == "__main__":
    main()
