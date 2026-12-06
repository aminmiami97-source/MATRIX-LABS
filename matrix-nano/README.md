# MATRIX NANO

MATRIX NANO is the MATRIX LABS small language-model project. **The recommended release path is version 0.2**, which keeps a general-chat assistant and adds coding capability through LoRA fine-tuning.

## Recommended: MATRIX NANO 0.2

MATRIX NANO 0.2 starts from the Apache-2.0-labelled `HuggingFaceTB/SmolLM2-360M-Instruct` model and fine-tunes a small adapter. It does not attempt to learn English from 2.22M random weights.

- Base model: approximately 360M parameters, already instruction-tuned.
- Adapter: LoRA rank 8 on attention query/value projections, approximately 819K trainable adapter parameters with the published architecture.
- Data mix: up to 8,000 general chat conversations, 3,000 programming instructions and a curated Roblox Luau set.
- General chat dataset: `HuggingFaceTB/smol-smoltalk`, whose dataset card declares Apache-2.0 and describes it as a subset adapted for models under 1B.
- Coding dataset: `ethanker/agentic_coding_dataset`, whose dataset card declares MIT.
- Interfaces: CLI and browser chat with a visible Send button.

**Important:** LoRA reduces the amount of newly trained weights. It does not reduce the 360M base model's size. The adapter is small, but inference still loads the base model.

### Train MATRIX NANO 0.2

Open the new Google Colab notebook:

[**MATRIX NANO 0.2 — General Chat + Coding**](https://colab.research.google.com/github/aminmiami97-source/MATRIX-LABS/blob/main/matrix-nano/colab_finetune.ipynb)

Choose Runtime → Change runtime type → T4 GPU, then run all cells. The notebook checks GPU availability before starting. It prepares a balanced dataset, fine-tunes the adapter, saves it to Google Drive, tests a general prompt and a Roblox Luau prompt, and launches the chat UI.

The new code and data notes are in [`lora/`](lora/README.md). Review [dataset and license notes](DATASET_SOURCES.md) before redistributing trained adapters.

## Legacy: MATRIX NANO 0.1

Version 0.1 was a 2,222,208-parameter GPT-style model trained from random initialization. It is kept for reproducibility, but its tiny random-initialized capacity produced incoherent responses in testing. It is **not** the recommended chatbot checkpoint.

The older trainer and chat files in this folder are for version 0.1 only.

## Versioning

- **0.1.0:** From-scratch 2.22M-parameter experimental model (legacy).
- **0.2.0:** SmolLM2-360M-Instruct base + small LoRA adapter for general chat and coding.

Generated code should be reviewed and tested in the target environment before use.
