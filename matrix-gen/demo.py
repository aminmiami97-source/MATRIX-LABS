from __future__ import annotations

import argparse
from pathlib import Path

import gradio as gr
import torch
from PIL import Image

from matrix_gen.data import supported_prompt_guide
from matrix_gen.diffusion import GaussianDiffusion
from matrix_gen.model import TinyTextUNet


class MatrixGenDemo:
    def __init__(self, checkpoint_path: str):
        path = Path(checkpoint_path)
        if not path.exists():
            raise FileNotFoundError(f"Missing model checkpoint: {path}. Train the model first.")
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        checkpoint = torch.load(path, map_location=self.device, weights_only=False)
        self.model = TinyTextUNet(**checkpoint.get("model_config", {})).to(self.device)
        self.model.load_state_dict(checkpoint["model"])
        self.model.eval()
        self.diffusion = GaussianDiffusion(
            timesteps=checkpoint.get("training_config", {}).get("diffusion_timesteps", 300),
            device=self.device,
        )
        self.step = checkpoint.get("step", "unknown")

    @torch.no_grad()
    def generate(self, prompt: str, steps: int, guidance: float, seed: int):
        if not prompt.strip():
            raise gr.Error("Enter a prompt first.")
        image = self.diffusion.sample(
            self.model, prompt, steps=int(steps), guidance=float(guidance), seed=int(seed)
        )[0]
        pixels = ((image.cpu().clamp(-1, 1) + 1) * 127.5).byte().permute(1, 2, 0).numpy()
        return Image.fromarray(pixels).resize((512, 512), Image.Resampling.NEAREST)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", default="checkpoints/matrix-gen-0.1/latest.pt")
    parser.add_argument("--share", action="store_true", help="Create a temporary public Gradio link.")
    args = parser.parse_args()
    app = MatrixGenDemo(args.checkpoint)

    with gr.Blocks(
        title="MATRIX GEN",
        theme=gr.themes.Soft(primary_hue="violet", neutral_hue="slate"),
    ) as ui:
        gr.Markdown("# MATRIX GEN\nTiny text-to-image model · 64×64 flat illustrations · trained from scratch")
        gr.Markdown(
            f"Checkpoint step: **{app.step}** · Experimental small model; not a photorealistic generator."
        )
        with gr.Row():
            with gr.Column(scale=1):
                prompt = gr.Textbox(
                    label="Prompt", lines=3,
                    value="a medium blue circle at the center on a cream background flat illustration",
                )
                steps = gr.Slider(12, 120, value=60, step=4, label="Sampling steps")
                guidance = gr.Slider(1, 6, value=3, step=0.25, label="Prompt guidance")
                seed = gr.Number(value=1234, precision=0, label="Seed")
                generate = gr.Button("Generate image", variant="primary")
            with gr.Column(scale=1):
                output = gr.Image(label="Generated image", type="pil", height=512)
        gr.Markdown("### Prompt guide\n" + supported_prompt_guide())
        generate.click(app.generate, inputs=[prompt, steps, guidance, seed], outputs=output)
    ui.launch(share=args.share)


if __name__ == "__main__":
    main()
