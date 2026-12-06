from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Iterable

import numpy as np
from datasets import load_dataset
from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers

SPECIAL_TOKENS = [
    "<|pad|>", "<|unk|>", "<|bos|>", "<|eos|>",
    "<|system|>", "<|user|>", "<|assistant|>",
]
ROLE_TOKENS = {
    "system": "<|system|>",
    "user": "<|user|>",
    "assistant": "<|assistant|>",
}
DATASET_ID = "juliannunezb/smoltalk-gpt2-sft"


def extract_messages(row: dict) -> list[tuple[str, str]]:
    messages = row.get("messages")
    if not isinstance(messages, list):
        return []
    cleaned = []
    for item in messages:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role", "")).strip().lower()
        content = item.get("content", "")
        if role not in ROLE_TOKENS or not isinstance(content, str):
            continue
        content = content.strip()
        if not content or len(content) > 12_000:
            continue
        cleaned.append((role, content))
    if not any(role == "user" for role, _ in cleaned):
        return []
    if not any(role == "assistant" for role, _ in cleaned):
        return []
    # Conservative exclusion of a few clearly unsuitable categories.
    combined = " ".join(content.lower() for _, content in cleaned)
    excluded_markers = (
        "sexual exploitation", "explicit sexual content", "pornographic",
        "self-harm instructions", "suicide instructions", "weapon construction",
        "bomb-making instructions", "drug synthesis instructions",
    )
    if any(marker in combined for marker in excluded_markers):
        return []
    return cleaned


def make_tokenizer(conversations: list[list[tuple[str, str]]], vocab_size: int) -> Tokenizer:
    tokenizer = Tokenizer(models.BPE(unk_token="<|unk|>"))
    byte_level = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tokenizer.pre_tokenizer = byte_level
    tokenizer.decoder = decoders.ByteLevel()
    trainer = trainers.BpeTrainer(
        vocab_size=vocab_size,
        min_frequency=2,
        special_tokens=SPECIAL_TOKENS,
        initial_alphabet=pre_tokenizers.ByteLevel.alphabet(),
        show_progress=True,
    )
    def text_stream() -> Iterable[str]:
        for conversation in conversations:
            for _, content in conversation:
                yield content
    tokenizer.train_from_iterator(text_stream(), trainer=trainer)
    for token in SPECIAL_TOKENS:
        if tokenizer.token_to_id(token) is None:
            raise RuntimeError(f"Tokenizer did not create required special token: {token}")
    return tokenizer


def encode_conversation(
    conversation: list[tuple[str, str]], tokenizer: Tokenizer
) -> tuple[list[int], list[int]]:
    ids = [tokenizer.token_to_id("<|bos|>")]
    loss_mask = [0]
    eos_id = tokenizer.token_to_id("<|eos|>")
    for role, content in conversation:
        role_id = tokenizer.token_to_id(ROLE_TOKENS[role])
        content_ids = tokenizer.encode(content, add_special_tokens=False).ids
        ids.append(role_id)
        loss_mask.append(0)
        assistant_target = 1 if role == "assistant" else 0
        ids.extend(content_ids)
        loss_mask.extend([assistant_target] * len(content_ids))
        ids.append(eos_id)
        loss_mask.append(assistant_target)
    return ids, loss_mask


def make_blocks(
    conversations: list[list[tuple[str, str]]],
    tokenizer: Tokenizer,
    block_size: int,
) -> tuple[np.ndarray, np.ndarray]:
    pad_id = tokenizer.token_to_id("<|pad|>")
    all_ids: list[list[int]] = []
    all_masks: list[list[int]] = []
    width = block_size + 1
    for conversation in conversations:
        ids, masks = encode_conversation(conversation, tokenizer)
        for start in range(0, max(0, len(ids) - 1), block_size):
            chunk_ids = ids[start:start + width]
            chunk_masks = masks[start:start + width]
            if len(chunk_ids) < 2 or not any(chunk_masks[1:]):
                continue
            padding = width - len(chunk_ids)
            chunk_ids += [pad_id] * padding
            chunk_masks += [0] * padding
            all_ids.append(chunk_ids)
            all_masks.append(chunk_masks)
    if not all_ids:
        raise RuntimeError("No assistant-token training blocks were created.")
    return np.asarray(all_ids, dtype=np.uint16), np.asarray(all_masks, dtype=np.uint8)


def parse_args():
    parser = argparse.ArgumentParser(description="Prepare MATRIX NANO chat data and a small BPE tokenizer.")
    parser.add_argument("--max-conversations", type=int, default=15_000)
    parser.add_argument("--vocab-size", type=int, default=2048)
    parser.add_argument("--block-size", type=int, default=256)
    parser.add_argument("--output", type=Path, default=Path("data"))
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def main():
    args = parse_args()
    if args.max_conversations < 100 or args.vocab_size < 512 or args.block_size < 32:
        raise ValueError("Use at least 100 conversations, a 512-token vocabulary and a 32-token block.")
    random.seed(args.seed)
    args.output.mkdir(parents=True, exist_ok=True)
    print(f"Streaming {args.max_conversations:,} conversations from {DATASET_ID}")
    stream = load_dataset(DATASET_ID, split="train", streaming=True)
    train_conversations: list[list[tuple[str, str]]] = []
    valid_conversations: list[list[tuple[str, str]]] = []
    examined = 0
    for row in stream:
        if examined >= args.max_conversations:
            break
        examined += 1
        conversation = extract_messages(row)
        if not conversation:
            continue
        if examined % 50 == 0:
            valid_conversations.append(conversation)
        else:
            train_conversations.append(conversation)
        if examined % 1000 == 0:
            print(f"Read {examined:,}/{args.max_conversations:,}; usable train={len(train_conversations):,}, validation={len(valid_conversations):,}")

    if len(train_conversations) < 100 or not valid_conversations:
        raise RuntimeError("Too few usable conversations. Check dataset access and format.")
    print("Training compact byte-level BPE tokenizer...")
    tokenizer = make_tokenizer(train_conversations, args.vocab_size)
    tokenizer_path = args.output / "tokenizer.json"
    tokenizer.save(str(tokenizer_path))
    print(f"Tokenizer vocabulary: {tokenizer.get_vocab_size():,}")

    print("Encoding and packing conversations...")
    train_ids, train_masks = make_blocks(train_conversations, tokenizer, args.block_size)
    valid_ids, valid_masks = make_blocks(valid_conversations, tokenizer, args.block_size)
    np.save(args.output / "train_ids.npy", train_ids)
    np.save(args.output / "train_masks.npy", train_masks)
    np.save(args.output / "valid_ids.npy", valid_ids)
    np.save(args.output / "valid_masks.npy", valid_masks)
    metadata = {
        "dataset": DATASET_ID,
        "declared_dataset_license": "Apache-2.0 (dataset card declaration; review upstream terms)",
        "examined_conversations": examined,
        "train_conversations": len(train_conversations),
        "validation_conversations": len(valid_conversations),
        "vocab_size": tokenizer.get_vocab_size(),
        "block_size": args.block_size,
        "train_blocks": int(train_ids.shape[0]),
        "validation_blocks": int(valid_ids.shape[0]),
    }
    (args.output / "data_info.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps(metadata, indent=2))
    print("Data preparation complete.")


if __name__ == "__main__":
    main()
