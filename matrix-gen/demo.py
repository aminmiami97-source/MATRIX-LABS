from __future__ import annotations

import argparse
from pathlib import Path

import gradio as gr
import torch
from PIL import Image

from matrix_gen.data import IMAGE_SIZE, encode_prompt, supported_prompt_guide
from matrix_gen.model import TinyCoordinateGenerator


class MatrixGenDemo:
    def __init__(self, checkpoint_path: str):
        path = Path(checkpoint_path)
        if not path.exists():
            raise FileNotFoundError(f"Checkpoint missing: {path}. Train MATRIX GEN first.")
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        checkpoint = torch.load(path, map_location=self.device, weights_only=False)
        self.model = TinyCoordinateGenerator(**checkpoint.get("model_config", {})).to(self.device)
        self.model.load_state_dict(checkpoint["model"])
        self.model.eval()
        self.step = checkpoint.get("step", "unknown")
        self.parameters = checkpoint.get("parameter_count", "unknown")
        axis = torch.linspace(-1.0, 1.0, IMAGE_SIZE, device=self.device)
        yy, xx = torch.meshgrid(axis, axis, indexing="ij")
        self.coordinates = torch.stack((xx, yy), dim=-1).reshape(-1, 2)

    @torch.no_grad()
    def generate(self, prompt: str, scale: int):
        if not prompt.strip():
            raise gr.Error("Enter a prompt first.")
        tokens = encode_prompt(prompt).to(self.device).unsqueeze(0)
        pixels = self.model(tokens, self.coordinates)[0]
        array = ((pixels.clamp(-1, 1) + 1) * 127.5).byte()
        array = array.reshape(IMAGE_SIZE, IMAGE_SIZE, 3).cpu().numpy()
        return Image.fromarray(array).resize(
            (IMAGE_SIZE * int(scale), IMAGE_SIZE * int(scale)), Image.Resampling.NEAREST
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", default="checkpoints/matrix-gen-tiny-0.2/latest.pt")
    parser.add_argument("--share", action="store_true", help="Create a temporary public Gradio link.")
    args = parser.parse_args()
    app = MatrixGenDemo(args.checkpoint)
    with gr.Blocks(title="MATRIX GEN", theme=gr.themes.Soft(primary_hue="violet", neutral_hue="slate")) as ui:
        gr.Markdown("# MATRIX GEN\nTiny text-to-image model · about 9K parameters · 32×32 flat illustrations")
        gr.Markdown(
            f"Checkpoint step: **{app.step}** · Parameters: **{app.parameters}** · "
            "One forward pass per image; this is an experimental icon generator."
        )
        with gr.Row():
            with gr.Column():
                prompt = gr.Textbox(
                    label="Prompt", lines=3,
                    value="a medium blue circle at the center on a cream background flat illustration",
                )
                scale = gr.Slider(1, 16, value=8, step=1, label="Nearest-neighbor display scale")
                generate = gr.Button("Generate image", variant="primary")
            with gr.Column():
                output = gr.Image(label="Generated image", type="pil", height=512)
        gr.Markdown("### Prompt guide\n" + supported_prompt_guide())
        generate.click(app.generate, inputs=[prompt, scale], outputs=output)
    ui.launch(share=args.share)


if __name__ == "__main__":
    main()
