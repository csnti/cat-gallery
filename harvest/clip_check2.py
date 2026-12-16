#!/usr/bin/env python3
"""Focused real-vs-fake CLIP comparison for a handful of images."""
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parent.parent
CLIP = ROOT / "harvest" / "clip"
CLASSES = {
    "real": [
        "a photograph of real cats with fur",
        "a close-up of a living cat's face",
        "cats sitting on a chair in a home",
        "a real cat with whiskers and detailed fur",
        "a photo of a cat taken with a camera",
        "a living cat lying on a wall",
        "a real cat outdoors",
    ],
    "figurine": [
        "a photograph of ceramic cat figurines",
        "cat figurines on a chair",
        "porcelain cat ornaments",
        "a collection of cat statues",
        "a cat doll sitting on a chair",
        "a plush cat toy",
        "a resin cat ornament",
    ],
    "painting": [
        "an oil painting of cats",
        "a watercolor painting of cats",
        "a drawing of cats",
        "an illustration of cats",
    ],
    "ai": [
        "an AI-generated image of cats",
        "a CGI render of cats",
        "a digital illustration of cats",
    ],
    "screen": [
        "a photograph of a computer screen showing cats",
        "a poster of cats",
        "a photo of a cat on a phone screen",
    ],
}
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
SIZE = 224


def prep(path, crop=1.0):
    im = Image.open(path).convert("RGB")
    w, h = im.size
    cw, ch = int(w * crop), int(h * crop)
    left, top = (w - cw) // 2, (h - ch) // 2
    im = im.crop((left, top, left + cw, top + ch))
    scale = SIZE / min(im.width, im.height)
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.BICUBIC)
    l = (im.width - SIZE) // 2; t = (im.height - SIZE) // 2
    im = im.crop((l, t, l + SIZE, t + SIZE))
    a = np.asarray(im, dtype=np.float32) / 255.0
    return ((a - MEAN) / STD).transpose(2, 0, 1)


def main():
    v = ort.InferenceSession(str(CLIP / "vision_model.onnx"), providers=["CPUExecutionProvider"])
    t = ort.InferenceSession(str(CLIP / "text_model.onnx"), providers=["CPUExecutionProvider"])
    tok = Tokenizer.from_file(str(CLIP / "tokenizer.json"))
    tok.enable_truncation(max_length=77); tok.no_padding()
    flat, owner = [], []
    for ci, (name, prompts) in enumerate(CLASSES.items()):
        for p in prompts:
            flat.append(p); owner.append(ci)
    enc = tok.encode_batch(flat)
    eot = tok.token_to_id("<|endoftext|>")
    ids = np.full((len(enc), max(len(e.ids) for e in enc)), eot, dtype=np.int64)
    for i, e in enumerate(enc): ids[i, :len(e.ids)] = e.ids
    emb = t.run(None, {"input_ids": ids})[0]
    emb /= np.linalg.norm(emb, axis=1, keepdims=True) + 1e-8
    temb = []
    for ci in range(len(CLASSES)):
        rows = [i for i, o in enumerate(owner) if o == ci]
        vv = emb[rows].mean(0); temb.append(vv / (np.linalg.norm(vv) + 1e-8))
    temb = np.stack(temb)

    targets = [
        ("docs/images/01_portrait_domestic-cat.jpg", "known real"),
        ("docs/images/11_portrait_domestic-cat.jpg", "Catlady 52"),
        ("docs/images/22_portrait_domestic-cat.jpg", "sabamiso 17"),
        ("docs/images/27_portrait_domestic-cat.jpg", "Catlady 13"),
        ("docs/images/29_portrait_domestic-cat.jpg", "new Colin 9"),
        ("docs/images/38_kitten_kitten.jpg", "new London 10"),
    ]
    for path, label in targets:
        p = ROOT / path
        print(f"\n{label}: {path}")
        for crop in (1.0, 0.7, 0.45, 0.3):
            pix = prep(p, crop)[None]
            ie = v.run(None, {"pixel_values": pix})[0][0]
            ie /= np.linalg.norm(ie) + 1e-8
            sims = (temb @ ie) * 100
            probs = np.exp(sims - sims.max()); probs /= probs.sum()
            order = sorted(zip(CLASSES, probs), key=lambda kv: kv[1], reverse=True)
            print(f"  crop {crop:.2f}: " + "  ".join(f"{k}={vv:.2f}" for k, vv in order))


if __name__ == "__main__":
    main()
