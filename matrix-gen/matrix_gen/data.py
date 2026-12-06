from __future__ import annotations

import random
import re

import numpy as np
import torch
from PIL import Image, ImageDraw
from torch.utils.data import Dataset

IMAGE_SIZE = 32
RENDER_SIZE = 64
PAD, BOS, EOS, UNK = 0, 1, 2, 3

COLORS = {
    "red": (232, 76, 76), "orange": (244, 145, 54), "yellow": (248, 207, 72),
    "green": (71, 177, 111), "teal": (54, 177, 173), "blue": (72, 132, 220),
    "purple": (146, 103, 204), "pink": (232, 126, 174), "white": (245, 246, 250),
    "brown": (151, 104, 70), "navy": (38, 51, 82), "coral": (236, 112, 99),
}
BACKGROUNDS = {
    "cream": (246, 237, 215), "sky": (190, 220, 243), "lavender": (222, 211, 244),
    "mint": (204, 234, 218), "peach": (249, 218, 199), "gray": (218, 222, 228),
    "midnight": (31, 39, 62), "white": (250, 250, 248), "sand": (224, 204, 166),
}
OBJECTS = ("circle", "square", "triangle", "star", "heart", "house", "tree", "sun", "moon", "flower", "cloud", "car")
SIZES = ("small", "medium", "large")
POSITIONS = ("center", "upper", "lower", "left", "right")

SPECIAL_TOKENS = ("<pad>", "<bos>", "<eos>", "<unk>")
VOCAB_WORDS = sorted(set(
    ["a", "the", "at", "on", "background", "flat", "illustration", "icon"]
    + list(COLORS.keys()) + list(BACKGROUNDS.keys()) + list(OBJECTS)
    + list(SIZES) + list(POSITIONS)
))
VOCAB = {word: index for index, word in enumerate(SPECIAL_TOKENS + tuple(VOCAB_WORDS))}
VOCAB_SIZE = len(VOCAB)
MAX_PROMPT_TOKENS = 16


def tokenize(prompt: str) -> list[str]:
    return re.findall(r"[a-z]+", prompt.lower())


def encode_prompt(prompt: str, max_length: int = MAX_PROMPT_TOKENS) -> torch.Tensor:
    words = tokenize(prompt)
    ids = [BOS] + [VOCAB.get(word, UNK) for word in words[: max_length - 2]] + [EOS]
    ids += [PAD] * (max_length - len(ids))
    return torch.tensor(ids, dtype=torch.long)


def _star_points(cx: int, cy: int, outer: float, inner: float, count: int = 5):
    points = []
    for i in range(count * 2):
        angle = -np.pi / 2 + i * np.pi / count
        radius = outer if i % 2 == 0 else inner
        points.append((cx + int(np.cos(angle) * radius), cy + int(np.sin(angle) * radius)))
    return points


def render_icon(spec: dict, rng: random.Random, size: int = RENDER_SIZE) -> Image.Image:
    bg = BACKGROUNDS[spec["background"]]
    fg = COLORS[spec["color"]]
    image = Image.new("RGB", (size, size), bg)
    draw = ImageDraw.Draw(image)
    centers = {
        "center": (32, 32), "upper": (32, 21), "lower": (32, 43),
        "left": (20, 32), "right": (44, 32),
    }
    cx, cy = centers[spec["position"]]
    cx += rng.randint(-2, 2)
    cy += rng.randint(-2, 2)
    radius = {"small": 11, "medium": 16, "large": 21}[spec["size"]]
    x0, y0, x1, y1 = cx - radius, cy - radius, cx + radius, cy + radius
    dark = tuple(max(0, int(channel * 0.72)) for channel in fg)
    outline = dark if spec["color"] != "white" else (170, 174, 184)
    width = 1 if radius < 16 else 2
    obj = spec["object"]

    if obj == "circle":
        draw.ellipse((x0, y0, x1, y1), fill=fg, outline=outline, width=width)
    elif obj == "square":
        draw.rounded_rectangle((x0, y0, x1, y1), radius=max(2, radius // 5), fill=fg, outline=outline, width=width)
    elif obj == "triangle":
        draw.polygon([(cx, y0), (x1, y1), (x0, y1)], fill=fg, outline=outline)
    elif obj == "star":
        draw.polygon(_star_points(cx, cy, radius, radius * 0.46), fill=fg, outline=outline)
    elif obj == "heart":
        points = [
            (cx, cy + radius), (cx - radius, cy - 1), (cx - radius, cy - radius * 0.55),
            (cx - radius * 0.55, cy - radius), (cx, cy - radius * 0.45),
            (cx + radius * 0.55, cy - radius), (cx + radius, cy - radius * 0.55),
            (cx + radius, cy - 1),
        ]
        draw.polygon(points, fill=fg, outline=outline)
    elif obj == "house":
        body_top = cy - radius // 3
        draw.rectangle((cx - radius * 0.72, body_top, cx + radius * 0.72, cy + radius * 0.76), fill=fg, outline=outline, width=width)
        draw.polygon([(cx - radius, body_top), (cx, cy - radius), (cx + radius, body_top)], fill=dark, outline=outline)
        draw.rectangle((cx - radius // 5, cy + radius // 5, cx + radius // 5, cy + radius * 0.76), fill=bg, outline=outline)
    elif obj == "tree":
        trunk_w = max(4, radius // 3)
        draw.rectangle((cx - trunk_w // 2, cy + radius // 5, cx + trunk_w // 2, cy + radius), fill=(126, 82, 55))
        draw.polygon([(cx, cy - radius), (cx - radius, cy + radius // 3), (cx + radius, cy + radius // 3)], fill=fg, outline=outline)
        draw.polygon([(cx, cy - radius // 2), (cx - radius * 0.78, cy + radius * 0.62), (cx + radius * 0.78, cy + radius * 0.62)], fill=fg, outline=outline)
    elif obj == "sun":
        for i in range(8):
            angle = i * np.pi / 4
            sx, sy = cx + int(np.cos(angle) * radius * 0.78), cy + int(np.sin(angle) * radius * 0.78)
            ex, ey = cx + int(np.cos(angle) * radius * 1.08), cy + int(np.sin(angle) * radius * 1.08)
            draw.line((sx, sy, ex, ey), fill=fg, width=max(2, radius // 5))
        draw.ellipse((cx - radius * .62, cy - radius * .62, cx + radius * .62, cy + radius * .62), fill=fg, outline=outline, width=width)
    elif obj == "moon":
        draw.ellipse((x0, y0, x1, y1), fill=fg)
        offset = max(5, radius // 2)
        draw.ellipse((cx - radius * .25 + offset, cy - radius, cx + radius * 1.25 + offset, cy + radius), fill=bg)
    elif obj == "flower":
        petal_r = max(4, radius // 2)
        for i in range(6):
            angle = i * np.pi / 3
            px, py = cx + int(np.cos(angle) * radius * 0.58), cy + int(np.sin(angle) * radius * 0.58)
            draw.ellipse((px - petal_r, py - petal_r, px + petal_r, py + petal_r), fill=fg, outline=outline, width=1)
        center_r = max(3, radius // 3)
        draw.ellipse((cx - center_r, cy - center_r, cx + center_r, cy + center_r), fill=(248, 207, 72), outline=outline)
    elif obj == "cloud":
        draw.ellipse((cx - radius, cy - radius // 3, cx + radius // 3, cy + radius * .65), fill=fg, outline=outline, width=width)
        draw.ellipse((cx - radius // 3, cy - radius, cx + radius, cy + radius * .58), fill=fg, outline=outline, width=width)
        draw.rectangle((cx - radius * .75, cy, cx + radius * .78, cy + radius * .58), fill=fg)
        draw.line((cx - radius * .75, cy + radius * .58, cx + radius * .78, cy + radius * .58), fill=outline, width=1)
    elif obj == "car":
        draw.rounded_rectangle((cx - radius, cy - radius // 3, cx + radius, cy + radius * .55), radius=4, fill=fg, outline=outline, width=width)
        draw.polygon([(cx - radius * .55, cy - radius // 3), (cx - radius // 4, cy - radius), (cx + radius * .55, cy - radius), (cx + radius * .85, cy - radius // 3)], fill=fg, outline=outline)
        wheel_r = max(3, radius // 4)
        for wx in (cx - radius * .55, cx + radius * .55):
            draw.ellipse((wx - wheel_r, cy + radius * .35, wx + wheel_r, cy + radius * .35 + wheel_r * 2), fill=(49, 54, 67))
    return image


def make_example(rng: random.Random):
    color = rng.choice(list(COLORS))
    background = rng.choice(list(BACKGROUNDS))
    spec = {
        "color": color,
        "background": background,
        "object": rng.choice(OBJECTS),
        "size": rng.choice(SIZES),
        "position": rng.choice(POSITIONS),
    }
    caption = (
        f"a {spec['size']} {color} {spec['object']} at the {spec['position']} "
        f"on a {background} background flat illustration"
    )
    image = render_icon(spec, rng).resize((IMAGE_SIZE, IMAGE_SIZE), Image.Resampling.BOX)
    return image, caption


class SyntheticShapesDataset(Dataset):
    """Deterministic procedural icon/caption pairs; no third-party images."""

    def __init__(self, length: int = 20_000, seed: int = 1234):
        self.length = int(length)
        self.seed = int(seed)

    def __len__(self):
        return self.length

    def __getitem__(self, index: int):
        rng = random.Random(self.seed + index * 1_000_003)
        image, caption = make_example(rng)
        array = np.asarray(image, dtype=np.float32) / 127.5 - 1.0
        tensor = torch.from_numpy(array).permute(2, 0, 1).contiguous()
        return tensor, encode_prompt(caption)


def supported_prompt_guide() -> str:
    return (
        "Try: a [small|medium|large] [color] [object] at the [center|upper|lower|left|right] "
        "on a [background] background flat illustration. Objects: " + ", ".join(OBJECTS)
        + ". Colors: " + ", ".join(COLORS) + ". Backgrounds: " + ", ".join(BACKGROUNDS) + "."
    )
