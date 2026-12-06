from __future__ import annotations

import argparse
import json
import random
import shutil
from contextlib import nullcontext
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from tqdm import tqdm

from matrix_nano.model import MatrixNanoGPT, NanoConfig, count_parameters


def parse_args():
    parser = argparse.ArgumentParser(description="Train MATRIX NANO from random initialization.")
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, default=Path("checkpoints/matrix-nano-0.1"))
    parser.add_argument("--steps", type=int, default=3000)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument("--eval-every", type=int, default=250)
    parser.add_argument("--eval-steps", type=int, default=20)
    parser.add_argument("--save-every", type=int, default=500)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--cpu", action="store_true")
    return parser.parse_args()


def load_blocks(directory: Path, split: str):
    ids = np.load(directory / f"{split}_ids.npy", mmap_mode="r")
    masks = np.load(directory / f"{split}_masks.npy", mmap_mode="r")
    if ids.ndim != 2 or masks.shape != ids.shape or ids.shape[1] < 2 or len(ids) == 0:
        raise ValueError(f"Invalid {split} arrays in {directory}")
    return ids, masks


def get_batch(ids, masks, batch_size: int, device: torch.device):
    indices = np.random.randint(0, len(ids), size=batch_size)
    selected_ids = np.asarray(ids[indices], dtype=np.int64)
    selected_masks = np.asarray(masks[indices], dtype=np.float32)
    x = torch.from_numpy(selected_ids[:, :-1]).to(device)
    y = torch.from_numpy(selected_ids[:, 1:]).to(device)
    mask = torch.from_numpy(selected_masks[:, 1:]).to(device)
    return x, y, mask


def masked_language_loss(logits: torch.Tensor, targets: torch.Tensor, mask: torch.Tensor):
    vocab_size = logits.shape[-1]
    losses = F.cross_entropy(
        logits.reshape(-1, vocab_size).float(),
        targets.reshape(-1),
        reduction="none",
    ).reshape_as(targets)
    weighted = (losses * mask).sum()
    return weighted / mask.sum().clamp_min(1.0)


@torch.no_grad()
def estimate_loss(model, ids, masks, batch_size: int, device: torch.device, eval_steps: int):
    model.eval()
    losses = []
    for _ in range(eval_steps):
        x, y, mask = get_batch(ids, masks, batch_size, device)
        logits = model(x)
        losses.append(float(masked_language_loss(logits, y, mask).item()))
    model.train()
    return sum(losses) / max(1, len(losses))


def save_checkpoint(model, config, step, train_loss, val_loss, args, parameter_count):
    args.output.mkdir(parents=True, exist_ok=True)
    checkpoint = {
        "model": model.state_dict(),
        "model_config": config.to_dict(),
        "step": step,
        "train_loss": train_loss,
        "validation_loss": val_loss,
        "parameter_count": parameter_count,
        "training_config": {
            "steps": args.steps,
            "batch_size": args.batch_size,
            "learning_rate": args.learning_rate,
            "seed": args.seed,
        },
    }
    torch.save(checkpoint, args.output / "checkpoint.pt")
    shutil.copy2(args.data / "tokenizer.json", args.output / "tokenizer.json")
    (args.output / "training.json").write_text(json.dumps({
        "step": step,
        "train_loss": train_loss,
        "validation_loss": val_loss,
        "parameters": parameter_count,
        "architecture": "matrix-nano-gpt",
    }, indent=2), encoding="utf-8")


def main():
    args = parse_args()
    if min(args.steps, args.batch_size, args.eval_every, args.eval_steps, args.save_every) < 1:
        raise ValueError("Training and evaluation counts must be positive.")
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)

    use_cuda = torch.cuda.is_available() and not args.cpu
    device = torch.device("cuda" if use_cuda else "cpu")
    if device.type == "cpu" and args.steps > 100:
        print("WARNING: CPU training is intended for short tests. Use a Colab GPU for a full run.")
    torch.set_num_threads(min(4, torch.get_num_threads()))
    train_ids, train_masks = load_blocks(args.data, "train")
    valid_ids, valid_masks = load_blocks(args.data, "valid")

    tokenizer_path = args.data / "tokenizer.json"
    if not tokenizer_path.exists():
        raise FileNotFoundError("Tokenizer missing. Run prepare_data.py first.")
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_file(str(tokenizer_path))
    config = NanoConfig(vocab_size=tokenizer.get_vocab_size())
    model = MatrixNanoGPT(config).to(device)
    parameter_count = count_parameters(model)
    print(f"Device: {device}")
    print(f"Trainable parameters: {parameter_count:,}")
    print(f"Train blocks: {len(train_ids):,}; validation blocks: {len(valid_ids):,}")
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate, betas=(0.9, 0.95), weight_decay=0.1)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.steps)
    scaler = torch.cuda.amp.GradScaler(enabled=use_cuda)

    best_validation = float("inf")
    progress = tqdm(range(1, args.steps + 1), desc="Training MATRIX NANO")
    for step in progress:
        model.train()
        x, y, mask = get_batch(train_ids, train_masks, args.batch_size, device)
        optimizer.zero_grad(set_to_none=True)
        amp_context = torch.autocast(device_type="cuda", dtype=torch.float16) if use_cuda else nullcontext()
        with amp_context:
            logits = model(x)
            loss = masked_language_loss(logits, y, mask)
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        scaler.step(optimizer)
        scaler.update()
        scheduler.step()

        if step % 25 == 0:
            progress.set_postfix(loss=f"{loss.item():.4f}", lr=f"{scheduler.get_last_lr()[0]:.2e}")

        if step % args.eval_every == 0 or step == args.steps:
            val_loss = estimate_loss(model, valid_ids, valid_masks, args.batch_size, device, args.eval_steps)
            train_loss = float(loss.item())
            progress.set_postfix(train=f"{train_loss:.4f}", val=f"{val_loss:.4f}")
            if val_loss < best_validation:
                best_validation = val_loss
                save_checkpoint(model, config, step, train_loss, val_loss, args, parameter_count)
                print(f"\nNew best checkpoint at step {step:,}; validation loss={val_loss:.4f}")
        elif step % args.save_every == 0:
            save_checkpoint(model, config, step, float(loss.item()), best_validation, args, parameter_count)

    print(f"Training finished. Best validation loss: {best_validation:.4f}")
    print(f"Checkpoint: {args.output / 'checkpoint.pt'}")


if __name__ == "__main__":
    main()
