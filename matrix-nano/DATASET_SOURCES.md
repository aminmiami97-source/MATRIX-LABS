# MATRIX NANO 0.2 sources

| Purpose | Source | Card-declared license |
|---|---|---|
| Base instruct model | [HuggingFaceTB/SmolLM2-360M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct) | Apache-2.0 |
| General chat SFT | [HuggingFaceTB/smol-smoltalk](https://huggingface.co/datasets/HuggingFaceTB/smol-smoltalk) | Apache-2.0 |
| Programming SFT | [ethanker/agentic_coding_dataset](https://huggingface.co/datasets/ethanker/agentic_coding_dataset) | MIT |
| Roblox scripting SFT | `lora/roblox_luau_seed.jsonl` | Original project-authored examples, MIT project code license |

The SmolLM2 360M Instruct model card describes an instruction-tuned 360M-class decoder model, trained with a mixture including public code data and other text sources. Its current Hugging Face card declares Apache-2.0.

The Smol-SmolTalk dataset card describes a 460k-example subset adapted for models under 1B parameters and declares Apache-2.0.

The agentic coding dataset card declares MIT, reports 146,250 rows, and says it combines CodeAlpaca-20k, Evol-CodeAlpaca, Code Review Instruct, APPS and Shell Command Instruct. It is therefore a compilation; check the card and upstream notices before redistributing derived artifacts.

Only small subsets are streamed in the training notebook. No datasets or base-model weights are committed to this repository. The training notebook does not push the adapter to a public model hub.
