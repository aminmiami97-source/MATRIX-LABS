# MATRIX NANO 0.1

MATRIX NANO is a small text-only conversational language model trained **from random initialization**. It is separate from MATRIX GEN (the image-model experiment).

## Initial model target

| Setting | Value |
|---|---:|
| Trainable parameters | **2,222,208** |
| Architecture | Decoder-only Transformer (GPT-style) |
| Layers | 4 |
| Hidden width | 192 |
| Attention heads | 4 |
| Token vocabulary | 2,048 |
| Context window | 256 tokens |
| Training examples | Up to 15,000 sampled conversations |
| Base model | None; random initialization |

The parameter count is tested exactly in CI. This is a compact research model, not a replacement for a large assistant. It should learn conversational format and simple responses, but broad knowledge, factual reliability and multi-step reasoning will be limited at this size.

## Training data

The starter notebook uses a **15,000-conversation subset** of `juliannunezb/smoltalk-gpt2-sft` from Hugging Face. Its dataset card declares Apache-2.0 and describes a 1.03M-row conversational SFT dataset derived from HuggingFaceTB SmolTalk. The notebook streams examples, trains its own 2,048-token byte-level BPE tokenizer and prepares assistant-masked next-token training blocks.

Dataset card: https://huggingface.co/datasets/juliannunezb/smoltalk-gpt2-sft

Review the dataset card and its attribution terms before redistributing model weights or dataset-derived artifacts. The dataset's declared license does not automatically resolve every upstream source's terms.

## Train in Google Colab

1. Open the notebook: [MATRIX NANO Training](https://colab.research.google.com/github/aminmiami97-source/MATRIX-LABS/blob/main/matrix-nano/colab_train.ipynb)
2. Choose Runtime → Change runtime type → GPU (T4 when available).
3. Run all cells. The notebook checks for CUDA and stops instead of silently starting a long CPU run.
4. Wait for preprocessing and the configured training steps to complete.
5. The checkpoint and tokenizer are copied to Google Drive under `MyDrive/MATRIX-NANO/`.

Starter configuration: 15,000 conversations, 2,048-token tokenizer, 256-token context, 3,000 optimizer steps, batch size 16. Actual runtime depends on the GPU, dataset streaming and Colab availability.

## Train locally

Python 3.10+:
```bash
pip install -r requirements.txt
python prepare_data.py --max-conversations 15000 --vocab-size 2048 --block-size 256
python train.py --steps 3000 --batch-size 16
python chat.py
```

On CPU, use a smaller experiment:
```bash
python train.py --steps 20 --batch-size 2 --eval-steps 2
```

A short smoke run verifies the pipeline; it is not enough to produce a useful chatbot.

## Chat

After training, run:
```bash
python chat.py
```
Or launch the local browser UI:
```bash
python demo.py
```

## Project files

- `matrix_nano/model.py`: small GPT-style decoder-only Transformer.
- `prepare_data.py`: stream conversations, train a small BPE tokenizer and prepare masked token blocks.
- `train.py`: next-token training with assistant-only loss, checkpoints and validation.
- `chat.py`: command-line chat interface.
- `demo.py`: Gradio chat interface.
- `colab_train.ipynb`: end-to-end Colab training notebook.
- `tests/test_model.py`: exact parameter budget and model/generation checks.

## What this model can realistically do

The initial goal is short, simple English conversations. It will not have the knowledge or reasoning ability of a multi-billion-parameter pretrained model. Training from scratch on a small subset is an experiment in building a compact language model, not a guarantee of strong general-purpose answers. Improve results by evaluating held-out prompts, reviewing samples and improving data quality before simply increasing training steps.

## License

The code in this folder is MIT licensed. Training data has its own separate license and terms (see the dataset card above).
