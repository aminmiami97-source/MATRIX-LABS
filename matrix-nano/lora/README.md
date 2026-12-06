# MATRIX NANO 0.2 — General Chat + Coding

MATRIX NANO 0.2 keeps the general-chat goal and adds a coding skill. It does **not** train a 360M language model from scratch.

## Why this is a better upgrade

The 0.1 model had only 2.22M randomly initialized parameters and learned from a small subset of conversations. That was not enough to learn fluent language. Version 0.2 starts from an existing instruction-tuned model and learns a small adapter.

- Base: `HuggingFaceTB/SmolLM2-360M-Instruct` (about 360M parameters, Apache-2.0).
- Fine-tuning: LoRA rank 8 on the attention query and value projections.
- Trainable adapter: approximately 819,200 parameters with the published base architecture; the script prints the exact count.
- Data: up to 8,000 general conversations, 3,000 programming instructions and curated Roblox Luau examples.
- General conversations: `HuggingFaceTB/smol-smoltalk` (Apache-2.0 dataset card; created for models under 1B).
- Coding instructions: `ethanker/agentic_coding_dataset` (MIT dataset card; 146k examples, compiled from multiple coding datasets).
- Roblox Luau examples: a small hand-curated project dataset in this folder.

The total base model is still ~360M parameters. LoRA keeps the *new trainable portion* small; it does not shrink the base model. The adapter file is much smaller than a full model checkpoint.

## Train using Colab

Open `colab_finetune.ipynb` from this repository:
https://colab.research.google.com/github/aminmiami97-source/MATRIX-LABS/blob/main/matrix-nano/colab_finetune.ipynb

Choose a T4 GPU, then run all cells. The notebook:
1. checks CUDA and refuses a long CPU fine-tune;
2. downloads the instruct base model;
3. streams and prepares a balanced chat/code dataset;
4. trains a LoRA adapter;
5. saves the adapter and tokenizer to Google Drive;
6. tests general chat and code prompts;
7. launches a browser demo with an explicit Send button.

The starter run uses 8,000 general and up to 3,000 coding examples, sequence length 512, LoRA rank 8 and 700 optimizer steps. GPU runtime is not guaranteed and depends on Colab availability. The model is already pretrained, so this is fine-tuning, not pretraining from zero.

## Local use

From this folder:
```bash
pip install -r requirements-lora.txt
python lora/prepare_sft.py --general-limit 8000 --code-limit 3000
python lora/train_lora.py --steps 700
python lora/chat.py
python lora/demo.py
```

## Important expectations

This approach should preserve much more language ability than the old 2.22M scratch model and teach additional code-response patterns. It does not guarantee perfect answers or correct Roblox scripts. Always test generated code in a safe Roblox Studio test place before using it in a real project. Code quality should be measured with held-out prompts and actual syntax/run tests, not only training loss.

## Dataset terms

The base model and general conversation dataset show Apache-2.0 on their cards; the coding dataset shows MIT. The coding set is a compilation of multiple sources, so its dataset card and upstream notices should be reviewed before redistributing model adapters. See `DATASET_SOURCES.md`.

## Version 0.1

The previous from-scratch model and trainer remain in the parent `matrix-nano/` folder for reproducibility. Version 0.2 saves adapters separately under `checkpoints/matrix-nano-0.2/`.
