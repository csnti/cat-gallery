#!/usr/bin/env python3
"""Zero-shot CLIP check: is each image a real cat, or something else?

Uses the small ONNX CLIP ViT-B/32 export from Xenova (downloaded into
harvest/clip/).  No PyTorch required.  Run from the project root:

    /home/chris/.venvs/catvision/bin/python harvest/vision_filter.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parent.parent
CLIP = ROOT / "harvest" / "clip"

PROMPTS = {
    "real": [
        "a photo of a real cat",
        "a photograph of a live domestic cat",
        "a real cat with fur and eyes",
        "a real kitten",
        "a cat sitting on the ground",
        "a close-up photo of a cat's face",
        "a cat outdoors in daylight",
        "a cat indoors on a sofa",
    ],
    "statue": [
        "a statue of a cat",
        "a cat figurine",
        "a sculpture of a cat",
        "a stone cat statue",
        "a ceramic cat ornament",
        "a bronze cat sculpture",
        "a wooden cat carving",
    ],
    "drawing": [
        "a drawing of a cat",
        "a painting of a cat",
        "an illustration of a cat",
        "a cartoon of a cat",
        "a sketch of a cat",
        "a watercolor painting of a cat",
        "a digital painting of a cat",
    ],
    "toy": [
        "a stuffed toy cat",
        "a plush cat",
        "a toy cat made of plastic",
        "a cat doll",
        "a cat mascot costume",
    ],
    "other_animal": [
        "a photo of a dog",
        "a photo of a fox",
        "a photo of a rabbit",
        "a photo of a squirrel",
        "a photo of a bird",
        "a photo of a teddy bear",
        "a photo of a raccoon",
    ],
    "no_cat": [
        "a photo of a landscape",
        "a photo of a person",
        "a photo of food",
        "a photo of an empty room",
        "a photo of a car",
        "a photo of flowers",
        "a photo of a building",
        "a photo of a plate",
    ],
    "image_of_cat": [
        "a photo of a cat on a screen",
        "a photo of a phone displaying a cat",
        "a photo of a poster of a cat",
        "a photo of a cat tattoo",
        "a photo of a cat logo",
    ],
}
CLASSES = list(PROMPTS)
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
SIZE = 224


def load_models():
    v = ort.InferenceSession(str(CLIP / "vision_model.onnx"), providers=["CPUExecutionProvider"])
    t = ort.InferenceSession(str(CLIP / "text_model.onnx"), providers=["CPUExecutionProvider"])
    return v, t


def text_embeddings(sess, tok):
    flat, owner = [], []
    for ci, name in enumerate(CLASSES):
        for p in PROMPTS[name]:
            flat.append(p)
            owner.append(ci)
    enc = tok.encode_batch(flat)
    eot = tok.token_to_id("<|endoftext|>")
    width = max(len(e.ids) for e in enc)
    ids = np.full((len(enc), width), eot, dtype=np.int64)
    for i, e in enumerate(enc):
        ids[i, :len(e.ids)] = e.ids
    emb = sess.run(None, {"input_ids": ids})[0]
    emb /= np.linalg.norm(emb, axis=1, keepdims=True) + 1e-8
    out = np.zeros((len(CLASSES), emb.shape[1]), dtype=np.float32)
    for ci in range(len(CLASSES)):
        rows = [i for i, o in enumerate(owner) if o == ci]
        v = emb[rows].mean(axis=0)
        out[ci] = v / (np.linalg.norm(v) + 1e-8)
    return out


def prep(path):
    im = Image.open(path).convert("RGB")
    w, h = im.size
    scale = SIZE / min(w, h)
    im = im.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.BICUBIC)
    left = (im.width - SIZE) // 2
    top = (im.height - SIZE) // 2
    im = im.crop((left, top, left + SIZE, top + SIZE))
    a = np.asarray(im, dtype=np.float32) / 255.0
    a = (a - MEAN) / STD
    return a.transpose(2, 0, 1)


def main():
    v, t = load_models()
    tok = Tokenizer.from_file(str(CLIP / "tokenizer.json"))
    tok.enable_truncation(max_length=77)
    tok.no_padding()
    temb = text_embeddings(t, tok)

    items = json.loads((ROOT / "docs" / "catalog.json").read_text())
    if "--pool" in sys.argv:
        pool = json.loads((ROOT / "harvest" / "pool_metrics.json").read_text())
        items = pool

    batch = 8
    results = []
    for start in range(0, len(items), batch):
        chunk = items[start:start + batch]
        pix = np.stack([prep(ROOT / "docs" / x["file"]) if "file" in x else prep(ROOT / x["local_file"])
                        for x in chunk])
        emb = v.run(None, {"pixel_values": pix})[0]
        emb /= np.linalg.norm(emb, axis=1, keepdims=True) + 1e-8
        sims = (emb @ temb.T) * 100.0
        probs = np.exp(sims - sims.max(axis=1, keepdims=True))
        probs /= probs.sum(axis=1, keepdims=True)
        for x, p in zip(chunk, probs):
            row = {c: float(p[i]) for i, c in enumerate(CLASSES)}
            results.append({
                "id": x["id"],
                "file": x.get("file") or x.get("local_file"),
                "faves": x.get("faves", 0),
                "title": x.get("title", ""),
                "top": sorted(row.items(), key=lambda kv: kv[1], reverse=True),
            })
        print(f"  {start + len(chunk)}/{len(items)}", file=sys.stderr)

    (ROOT / "harvest" / "vision_scores.json").write_text(
        json.dumps(results, indent=1, ensure_ascii=False))
    print(f"{'id':24} {'real':>6} {'statue':>7} {'draw':>6} {'toy':>6} {'other':>6} {'nocat':>6} {'screen':>6}  verdict")
    for r in results:
        d = dict(r["top"])
        verdict = "CAT" if d["real"] > max(d["statue"], d["drawing"], d["toy"], d["other_animal"], d["no_cat"], d["image_of_cat"]) else "CHECK"
        print(f"{r['id'][:24]:24} {d['real']:6.2f} {d['statue']:7.2f} {d['drawing']:6.2f} "
              f"{d['toy']:6.2f} {d['other_animal']:6.2f} {d['no_cat']:6.2f} {d['image_of_cat']:6.2f}  {verdict}  {r['title'][:35]}")


if __name__ == "__main__":
    main()
