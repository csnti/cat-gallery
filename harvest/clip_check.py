#!/usr/bin/env python3
"""Ad-hoc CLIP prompt comparison for a few suspicious images."""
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
        "a close-up photograph of a real cat's face",
        "a photograph of a living cat with detailed fur",
        "a real cat lying on a wall",
        "a real cat sitting outdoors",
        "a cat with natural eyes and whiskers",
        "a real cat in a garden",
    ],
    "statue": [
        "a stone statue of a cat",
        "a bronze sculpture of a cat",
        "a cat statue in a garden",
        "a garden ornament shaped like a cat",
        "a ceramic cat figurine",
        "a cat made of stone",
    ],
    "toy": [
        "a stuffed animal cat",
        "a plush toy cat",
        "a toy cat on a bed",
    ],
    "drawing": [
        "a painting of a cat",
        "a drawing of a cat",
        "an illustration of a cat",
    ],
    "screen": [
        "a photo of a cat on a screen",
        "a poster of a cat",
        "a cat on a computer monitor",
    ],
    "other": [
        "a photo of a dog",
        "a photo of a person",
        "a photo of a garden",
        "a photo of a road",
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
    l = (im.width - SIZE) // 2
    t = (im.height - SIZE) // 2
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

    cat = json.loads((ROOT / "docs" / "catalog.json").read_text())
    wanted = {"flickr:38998167684", "flickr:4227907168", "flickr:4337441548",
              "flickr:46106952034", "inat:250577036", "inat:341692849"}
    for x in cat:
        if x["id"] not in wanted: continue
        p = ROOT / "docs" / x["file"]
        print(f"\n{x['id']} {x['file']}")
        for crop in (1.0, 0.7, 0.45):
            pix = prep(p, crop)[None]
            ie = v.run(None, {"pixel_values": pix})[0][0]
            ie /= np.linalg.norm(ie) + 1e-8
            sims = (temb @ ie) * 100
            probs = np.exp(sims - sims.max()); probs /= probs.sum()
            order = sorted(zip(CLASSES, probs), key=lambda kv: kv[1], reverse=True)
            print(f"  crop {crop:.2f}: " + "  ".join(f"{k}={v:.2f}" for k, v in order))


if __name__ == "__main__":
    main()
