from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any

from datasets import load_dataset

from sft_utils import clean_messages

GENERAL_DATASET = "HuggingFaceTB/smol-smoltalk"
CODE_DATASET = "ethanker/agentic_coding_dataset"
SYSTEM_PROMPT = (
    "You are MATRIX NANO, a helpful general-purpose assistant. "
    "Be clear, accurate and friendly. For programming requests, provide complete "
    "examples, explain where code belongs when relevant, and state important assumptions."
)
SEED_PATH = Path(__file__).with_name("roblox_luau_seed.jsonl")


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def normalize_general(row: dict) -> dict | None:
    messages = clean_messages(row.get("messages"), max_messages=10, max_chars=4500)
    if not messages:
        return None
    if not any(item["role"] == "system" for item in messages):
        messages.insert(0, {"role": "system", "content": SYSTEM_PROMPT})
    while messages and messages[-1]["role"] != "assistant":
        messages.pop()
    if len(messages) < 3:
        return None
    return {"messages": messages, "source": "general"}


def normalize_code(row: dict) -> dict | None:
    instruction = _text(row.get("instruction"))
    output = _text(row.get("output"))
    extra = _text(row.get("input"))
    if not instruction or not output:
        return None
    if len(instruction) > 4000 or len(output) > 7000 or len(extra) > 2000:
        return None
    source = str(row.get("source", "")).lower()
    if "shell" in source or "command line" in source:
        return None
    full_instruction = instruction
    if extra:
        full_instruction += "\n\nAdditional context:\n" + extra
    return {
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": full_instruction},
            {"role": "assistant", "content": output},
        ],
        "source": "coding",
    }


def load_luau_examples() -> list[dict]:
    examples = []
    with SEED_PATH.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            messages = clean_messages(row.get("messages"), max_messages=6, max_chars=9000)
            if not messages:
                continue
            if not any(item["role"] == "system" for item in messages):
                messages.insert(0, {"role": "system", "content": SYSTEM_PROMPT})
            while messages and messages[-1]["role"] != "assistant":
                messages.pop()
            if len(messages) >= 3:
                examples.append({"messages": messages, "source": "roblox-luau"})
    return examples


def write_jsonl(path: Path, rows: list[dict]):
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Prepare a balanced MATRIX NANO general-chat + coding dataset."
    )
    parser.add_argument("--general-limit", type=int, default=8000)
    parser.add_argument("--code-limit", type=int, default=3000)
    parser.add_argument("--output", type=Path, default=Path("data-lora"))
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def stream_subset(dataset_id: str, limit: int, normalizer, label: str) -> list[dict]:
    dataset = load_dataset(dataset_id, split="train", streaming=True)
    selected = []
    examined = 0
    for row in dataset:
        examined += 1
        normalized = normalizer(row)
        if normalized is not None:
            selected.append(normalized)
        if len(selected) >= limit:
            break
        if examined % 1000 == 0:
            print(f"{label}: examined {examined:,}; selected {len(selected):,}/{limit:,}")
    print(f"{label}: selected {len(selected):,} examples")
    return selected


def main():
    args = parse_args()
    if args.general_limit < 100 or args.code_limit < 100:
        raise ValueError("Use at least 100 general and 100 coding examples.")
    random.seed(args.seed)

    print("Streaming general conversations...")
    general = stream_subset(GENERAL_DATASET, args.general_limit, normalize_general, "general")
    print("Streaming programming instructions...")
    coding = stream_subset(CODE_DATASET, args.code_limit, normalize_code, "coding")
    luau = load_luau_examples()

    if len(general) < 100 or len(coding) < 100:
        raise RuntimeError(
            "Too few examples were read. Check Hugging Face dataset IDs, access and schemas."
        )

    rows = general + coding + luau
    random.shuffle(rows)
    validation_count = max(1, int(len(rows) * 0.05))
    validation = rows[:validation_count]
    training = rows[validation_count:]

    args.output.mkdir(parents=True, exist_ok=True)
    write_jsonl(args.output / "train.jsonl", training)
    write_jsonl(args.output / "valid.jsonl", validation)
    info = {
        "general_dataset": GENERAL_DATASET,
        "coding_dataset": CODE_DATASET,
        "general_examples": len(general),
        "coding_examples": len(coding),
        "roblox_luau_examples": len(luau),
        "train_examples": len(training),
        "validation_examples": len(validation),
        "seed": args.seed,
    }
    (args.output / "data_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(json.dumps(info, indent=2))
    print(f"Prepared data at: {args.output.resolve()}")


if __name__ == "__main__":
    main()
