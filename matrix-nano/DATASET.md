# MATRIX NANO starter training data

The Colab notebook streams up to 15,000 conversations from:

- Dataset: `juliannunezb/smoltalk-gpt2-sft`
- Dataset card: https://huggingface.co/datasets/juliannunezb/smoltalk-gpt2-sft
- License declared on the dataset card: Apache-2.0
- Dataset card reports roughly 1.03 million training rows.
- The rows include structured messages and assistant-response token masks.

The project does not commit the dataset or its prepared token arrays. It creates a fresh 2,048-token byte-level BPE tokenizer from the selected training subset. The preprocessing script reserves every 50th usable conversation for validation and applies training loss only to assistant messages.

The dataset card describes the source as a tokenized SmolTalk conversion. The dataset's declared license does not automatically settle the terms of every upstream constituent dataset. Review the dataset card and upstream provenance before redistributing trained weights or data-derived artifacts.

No user chat is uploaded by the local chat interface or training scripts.
