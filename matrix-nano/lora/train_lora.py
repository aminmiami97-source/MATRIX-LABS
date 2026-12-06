from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

import torch
from torch.utils.data import DataLoader, Dataset
from tqdm import tqdm

from sft_utils import collate_batch, encode_assistant_only

BASE_MODEL = "HuggingFaceTB/SmolLM2-360M-Instruct"


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on {path}:{line_number}") from exc
            if isinstance(row.get("messages"), list):
                rows.append(row)
    return rows


class TokenizedChatDataset(Dataset):
    def __init__(self, rows: list[dict], tokenizer, max_length: int):
        self.examples = []
        skipped = 0
        for row in rows:
            try:
                encoded = encode_assistant_only(row["messages"], tokenizer, max_length=max_length)
            except (ValueError, TypeError, KeyError):
                skipped += 1
                continue
            if encoded is None:
                skipped += 1
                continue
            self.examples.append(encoded)
        print(f"Tokenized {len(self.examples):,} examples; skipped {skipped:,} examples.")

    def __len__(self):
        return len(self.examples)

    def __getitem__(self, index):
        return self.examples[index]


def parse_args():
    parser = argparse.ArgumentParser(description="LoRA fine-tune MATRIX NANO on general chat and coding.")
    parser.add_argument("--data", type=Path, default=Path("data-lora"))
    parser.add_argument("--output", type=Path, default=Path("checkpoints/matrix-nano-0.2"))
    parser.add_argument("--base-model", default=BASE_MODEL)
    parser.add_argument("--steps", type=int, default=700)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--grad-accum", type=int, default=8)
    parser.add_argument("--max-length", type=int, default=512)
    parser.add_argument("--learning-rate", type=float, default=1e-4)
    parser.add_argument("--eval-every", type=int, default=100)
    parser.add_argument("--eval-batches", type=int, default=20)
    parser.add_argument("--lora-rank", type=int, default=8)
    parser.add_argument("--cpu-test", action="store_true")
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


@torch.no_grad()
def evaluate(model, loader, device, use_amp, max_batches):
    model.eval()
    losses = []
    for index, batch in enumerate(loader):
        if index >= max_batches:
            break
        batch = {key: value.to(device) for key, value in batch.items()}
        if use_amp:
            with torch.autocast(device_type="cuda", dtype=torch.float16):
                loss = model(**batch).loss
        else:
            loss = model(**batch).loss
        losses.append(float(loss.detach().float().item()))
    model.train()
    return sum(losses) / max(1, len(losses))


def main():
    args = parse_args()
    if min(args.steps, args.batch_size, args.grad_accum, args.max_length, args.eval_every) < 1:
        raise ValueError("Training sizes must be positive.")
    if args.max_length > 2048:
        raise ValueError("For the first MATRIX NANO run, keep max-length at or below 2048.")

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)

    use_cuda = torch.cuda.is_available() and not args.cpu_test
    if not use_cuda and args.steps > 10:
        raise RuntimeError(
            "GPU not detected. Start Colab with Runtime > Change runtime type > T4 GPU. "
            "Use --cpu-test for a tiny pipeline smoke test only."
        )
    device = torch.device("cuda" if use_cuda else "cpu")
    dtype = torch.float16 if use_cuda else torch.float32
    torch.set_num_threads(min(4, torch.get_num_threads()))

    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import LoraConfig, get_peft_model, TaskType

    print(f"Loading tokenizer and base model: {args.base_model}")
    tokenizer = AutoTokenizer.from_pretrained(args.base_model, use_fast=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    train_rows = read_jsonl(args.data / "train.jsonl")
    valid_rows = read_jsonl(args.data / "valid.jsonl")
    train_dataset = TokenizedChatDataset(train_rows, tokenizer, args.max_length)
    valid_dataset = TokenizedChatDataset(valid_rows, tokenizer, args.max_length)
    if len(train_dataset) < 100 or len(valid_dataset) < 10:
        raise RuntimeError("Too few usable tokenized examples. Re-run prepare_sft.py and inspect data-lora/.")

    collate = lambda items: collate_batch(items, tokenizer.pad_token_id)
    train_loader = DataLoader(
        train_dataset,
        batch_size=args.batch_size,
        shuffle=True,
        collate_fn=collate,
        drop_last=True,
        pin_memory=use_cuda,
    )
    valid_loader = DataLoader(
        valid_dataset,
        batch_size=args.batch_size,
        shuffle=False,
        collate_fn=collate,
        pin_memory=use_cuda,
    )

    base_model = AutoModelForCausalLM.from_pretrained(
        args.base_model,
        torch_dtype=dtype,
        low_cpu_mem_usage=True,
    )
    base_model.config.use_cache = False
    try:
        base_model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    except TypeError:
        base_model.gradient_checkpointing_enable()
    if hasattr(base_model, "enable_input_require_grads"):
        base_model.enable_input_require_grads()

    lora_config = LoraConfig(
        r=args.lora_rank,
        lora_alpha=args.lora_rank * 2,
        lora_dropout=0.05,
        bias="none",
        task_type=TaskType.CAUSAL_LM,
        target_modules=["q_proj", "v_proj"],
    )
    model = get_peft_model(base_model, lora_config).to(device)
    trainable = sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad)
    total = sum(parameter.numel() for parameter in model.parameters())
    print(f"Device: {device}")
    print(f"Base + adapter total parameters: {total:,}")
    print(f"Trainable LoRA adapter parameters: {trainable:,}")
    print(f"Training examples: {len(train_dataset):,}; validation examples: {len(valid_dataset):,}")
    print(f"Effective batch size: {args.batch_size * args.grad_accum}")

    optimizer = torch.optim.AdamW(
        [parameter for parameter in model.parameters() if parameter.requires_grad],
        lr=args.learning_rate,
        betas=(0.9, 0.999),
        weight_decay=0.01,
    )
    warmup_steps = max(10, int(args.steps * 0.05))

    def learning_rate(step: int):
        if step < warmup_steps:
            return (step + 1) / warmup_steps
        progress = min(1.0, (step - warmup_steps) / max(1, args.steps - warmup_steps))
        return 0.5 * (1.0 + math.cos(math.pi * progress))

    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, learning_rate)
    scaler = torch.cuda.amp.GradScaler(enabled=use_cuda)
    train_iterator = iter(train_loader)
    best_eval = float("inf")
    args.output.mkdir(parents=True, exist_ok=True)
    optimizer.zero_grad(set_to_none=True)
    running_loss = 0.0

    progress = tqdm(range(1, args.steps + 1), desc="Fine-tuning MATRIX NANO 0.2")
    for step in progress:
        model.train()
        accumulated = 0.0
        for _ in range(args.grad_accum):
            try:
                batch = next(train_iterator)
            except StopIteration:
                train_iterator = iter(train_loader)
                batch = next(train_iterator)
            batch = {key: value.to(device, non_blocking=use_cuda) for key, value in batch.items()}

            if use_cuda:
                with torch.autocast(device_type="cuda", dtype=torch.float16):
                    loss = model(**batch).loss / args.grad_accum
            else:
                loss = model(**batch).loss / args.grad_accum
            scaler.scale(loss).backward()
            accumulated += float(loss.detach().float().item())

        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(
            [parameter for parameter in model.parameters() if parameter.requires_grad],
            1.0,
        )
        scaler.step(optimizer)
        scaler.update()
        optimizer.zero_grad(set_to_none=True)
        scheduler.step()

        running_loss = accumulated
        if step % 10 == 0:
            progress.set_postfix(loss=f"{running_loss:.4f}", lr=f"{scheduler.get_last_lr()[0]:.2e}")

        if step % args.eval_every == 0 or step == args.steps:
            eval_loss = evaluate(model, valid_loader, device, use_cuda, args.eval_batches)
            print(f"\nStep {step:,}: train_loss={running_loss:.4f}, validation_loss={eval_loss:.4f}")
            if eval_loss < best_eval:
                best_eval = eval_loss
                model.save_pretrained(args.output)
                tokenizer.save_pretrained(args.output)
                info = {
                    "version": "0.2.0",
                    "base_model": args.base_model,
                    "step": step,
                    "best_validation_loss": best_eval,
                    "last_training_loss": running_loss,
                    "total_parameters": total,
                    "trainable_adapter_parameters": trainable,
                    "lora_rank": args.lora_rank,
                    "target_modules": ["q_proj", "v_proj"],
                    "max_length": args.max_length,
                    "training_examples": len(train_dataset),
                    "validation_examples": len(valid_dataset),
                }
                (args.output / "training.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
                print(f"Saved new best adapter to {args.output}")

    print(f"Finished. Best validation loss: {best_eval:.4f}")
    print(f"Adapter: {args.output.resolve()}")


if __name__ == "__main__":
    main()
