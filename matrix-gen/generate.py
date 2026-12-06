from __future__ import annotations

import argparse
from pathlib import Path

import torch
from PIL import Image

from matrix_gen.data import IMAGE_SIZE, VOCAB, encode_prompt, supported_prompt_guide
from matrix_gen.model import TinyCoordinateGenerator


def main():
    parser = argparse.ArgumentParser(description="Generate a simple icon with tiny MATRIX GEN.")
    parser.add_argument("prompt", nargs="?", help="A short prompt describing one flat icon")
    parser.add_argument("--checkpoint", type=Path, default=Path("checkpoints/matrix-gen-tiny-0.2/latest.pt"))
    parser.add_argument("--output", type=Path, default=Path("matrix-gen-output.png"))
    parser.add_argument("--scale", type=int, default=8, help="Nearest-neighbor display scale")
    parser.add_argument("--guide", action="store_true")
    args = parser.parse_args()
    if args.guide:
        print(supported_prompt_guide())
        return
    if not args.prompt:
        parser.error("Please provide a prompt or use --guide.")
    if not args.checkpoint.exists():
        raise FileNotFoundError(
            f"Trained checkpoint not found: {args.checkpoint}. Run the new tiny-model training notebook first."
        )

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    checkpoint = torch.load(args.checkpoint, map_location=device, weights_only=False)
    model = TinyCoordinateGenerator(**checkpoint.get("model_config", {})).to(device)
    model.load_state_dict(checkpoint["model"])
    model.eval()

    axis = torch.linspace(-1.0, 1.0, IMAGE_SIZE, device=device)
    yy, xx = torch.meshgrid(axis, axis, indexing="ij")
    coordinates = torch.stack((xx, yy), dim=-1).reshape(-1, 2)
    tokens = encode_prompt(args.prompt).to(device).unsqueeze(0)
    with torch.no_grad():
        pixels = model(tokens, coordinates)[0]
    array = ((pixels.clamp(-1, 1) + 1) * 127.5).byte().reshape(IMAGE_SIZE, IMAGE_SIZE, 3).cpu().numpy()
    image = Image.fromarray(array)
    if args.scale > 1:
        image = image.resize((IMAGE_SIZE * args.scale, IMAGE_SIZE * args.scale), Image.Resampling.NEAREST)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    image.save(args.output)
    print(f"Saved {args.output.resolve()} using one model forward pass.")
    print(f"Checkpoint training step: {checkpoint.get('step', 'unknown')}")
    print(f"Trainable parameters: {checkpoint.get('parameter_count', 'unknown'):,}")


if __name__ == "__main__":
    main()
