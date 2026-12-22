"""Training trial for the safety kit (D48): one small classifier per kit item from marked pictures.

Not wired into live vision. Two modes, each in its own environment:

    # 1. Current model on the held-out pictures (main .venv, no torch):
    .venv/Scripts/python tools/train_kit.py --zip sampati-training.zip --baseline
    # 2. Train, compare with step 1, export ONNX (local/train-venv, torch):
    local/train-venv/Scripts/python tools/train_kit.py --zip sampati-training.zip
    # Pipeline check on made-up pictures:
    local/train-venv/Scripts/python tools/train_kit.py --smoke

The zip is the Training screen export (labels.json, images/). Each item's classifier sees only the
item's body area of the person box (vision/ppe/items.py AREA_BANDS). Pictures marked Can't tell are
left out. The held-out split is fixed by a hash of the picture id, so both modes use the same one.
MobileNetV3-Small starts from random weights: the licence of the ImageNet weights is not stated
clearly, so they are not used (D48). torch is imported inside functions so the main venv type-checks.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import logging
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vision.ppe.items import AREA_BANDS, BodyArea  # noqa: E402  (pure constants, no model)

logger = logging.getLogger("train_kit")

MODELS = ROOT / "local" / "models"
BASELINE = MODELS / "kit-baseline.json"
HELD_OUT_SHARE = 0.25
HASH_BUCKETS = 1000
SIZE = 128  # classifier input, pixels
EPOCHS = 8
BATCH = 16
LEARNING_RATE = 1e-3
SMOKE_PER_CLASS = 40
SMOKE_SIDE = 256
OPSET = 17

Example = tuple[bytes, dict[str, float], bool]  # picture bytes, person box in the picture, worn


def held_out(sample_id: str) -> bool:
    bucket = int(hashlib.sha256(sample_id.encode()).hexdigest(), 16) % HASH_BUCKETS
    return bucket < HELD_OUT_SHARE * HASH_BUCKETS


def load_zip(path: Path) -> tuple[list[dict[str, Any]], dict[str, bytes]]:
    with zipfile.ZipFile(path) as archive:
        labels = json.loads(archive.read("labels.json"))
        files = {s["file"]: archive.read(s["file"]) for s in labels["samples"]}
    return labels["items"], {**files, "__samples__": json.dumps(labels["samples"]).encode()}


def examples(
    items: list[dict[str, Any]], files: dict[str, bytes]
) -> dict[str, tuple[list[Example], list[Example]]]:
    """Per item name: (train, held out) examples, Yes and No only."""
    samples = json.loads(files["__samples__"])
    out: dict[str, tuple[list[Example], list[Example]]] = {}
    for item in items:
        train: list[Example] = []
        test: list[Example] = []
        for s in samples:
            value = s["labels"].get(item["id"])
            if value in ("yes", "no"):
                (test if held_out(s["id"]) else train).append(
                    (files[s["file"]], s["box"]["cut"], value == "yes")
                )
        if train and test:
            out[item["name"]] = (train, test)
    return out


def band(item_area: str) -> tuple[float, float]:
    return AREA_BANDS[BodyArea(item_area)]


def area_crop(data: bytes, cut: dict[str, float], area: str) -> Any:
    """The item's body area of the person, as a PIL picture."""
    from PIL import Image

    picture = Image.open(io.BytesIO(data)).convert("RGB")
    width, height = picture.size
    top, bottom = band(area)
    tall = cut["y2"] - cut["y1"]
    box = (
        cut["x1"] * width,
        (cut["y1"] + top * tall) * height,
        cut["x2"] * width,
        (cut["y1"] + bottom * tall) * height,
    )
    return picture.crop(box).resize((SIZE, SIZE))


def tensors(rows: list[Example], area: str) -> tuple[Any, Any]:
    import numpy as np
    import torch  # type: ignore[import-not-found,unused-ignore]

    pictures = [np.asarray(area_crop(d, c, area), dtype=np.float32) / 255.0 for d, c, _ in rows]
    x = torch.from_numpy(np.stack(pictures)).permute(0, 3, 1, 2).contiguous()
    y = torch.tensor([1 if worn else 0 for _, _, worn in rows])
    return x, y


def train_one(train: list[Example], area: str, device: str) -> Any:
    import torch
    import torchvision  # type: ignore[import-not-found,unused-ignore]

    model = torchvision.models.mobilenet_v3_small(weights=None, num_classes=2).to(device)
    x, y = tensors(train, area)
    optimiser = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE)
    loss_fn = torch.nn.CrossEntropyLoss()
    model.train()
    for _ in range(EPOCHS):
        order = torch.randperm(len(x))
        for start in range(0, len(x), BATCH):
            pick = order[start : start + BATCH]
            if len(pick) < 2:  # batch norm needs two pictures
                continue
            optimiser.zero_grad()
            loss = loss_fn(model(x[pick].to(device)), y[pick].to(device))
            loss.backward()
            optimiser.step()
    return model.eval()


def accuracy(model: Any, test: list[Example], area: str, device: str) -> float:
    import torch

    x, y = tensors(test, area)
    with torch.no_grad():
        said = model(x.to(device)).argmax(dim=1).cpu()
    return float((said == y).float().mean())


def export_onnx(model: Any, name: str, device: str) -> Path:
    import torch

    MODELS.mkdir(parents=True, exist_ok=True)
    out = MODELS / f"kit-{name.lower().replace(' ', '-')}.onnx"
    sample = torch.zeros(1, 3, SIZE, SIZE, device=device)
    torch.onnx.export(
        model,
        (sample,),
        str(out),
        opset_version=OPSET,
        input_names=["image"],
        output_names=["logits"],
        verbose=False,
    )
    return out


def run_training(items: list[dict[str, Any]], files: dict[str, bytes]) -> int:
    import torch

    device = "cuda" if torch.cuda.is_available() else "cpu"
    logger.info(
        "torch %s, device %s %s",
        torch.__version__,
        device,
        torch.cuda.get_device_name(0) if device == "cuda" else "",
    )
    baseline = json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.is_file() else {}
    areas = {i["name"]: i["body_area"] for i in items}
    for name, (train, test) in examples(items, files).items():
        started = time.monotonic()
        if device == "cuda":
            torch.cuda.reset_peak_memory_stats()
        model = train_one(train, areas[name], device)
        right = accuracy(model, test, areas[name], device)
        out = export_onnx(model, name, device)
        peak = torch.cuda.max_memory_allocated() / 2**20 if device == "cuda" else 0.0
        now = baseline.get(name)
        logger.info(
            "%s: %d train, %d held out, new %.0f%% right, current model %s, %.1f s, peak GPU %.0f MB, %s",
            name,
            len(train),
            len(test),
            right * 100,
            "not measured" if now is None else f"{now * 100:.0f}%",
            time.monotonic() - started,
            peak,
            out.name,
        )
    return 0


def run_baseline(items: list[dict[str, Any]], files: dict[str, bytes]) -> int:
    """Main venv: the current Grounding DINO check on the same held-out pictures."""
    import cv2
    import numpy as np

    from contracts.training import Rect
    from vision.ppe.hub import load_pinned
    from vision.ppe.items import DEFAULT_MIN_SCORE, PpeItem
    from vision.training.check import best_scores
    from vision.training.cutout import as_crop

    detector, tokenizer = load_pinned()
    from vision.ppe.prompt import build_prompt

    kit = {
        i["name"]: PpeItem(
            i["id"], i["name"], i.get("words") or f"{i['name'].lower()}.", BodyArea(i["body_area"])
        )
        for i in items
    }
    result: dict[str, float] = {}
    for name, (_, test) in examples(items, files).items():
        prompt = build_prompt([kit[name]], tokenizer)
        right = 0
        for data, cut, worn in test:
            decoded = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            if decoded is None:
                continue
            image = cv2.cvtColor(decoded, cv2.COLOR_BGR2RGB)
            crop = as_crop(np.asarray(image, dtype=np.uint8), Rect(**cut))
            score = best_scores(detector.detect(crop.image, prompt, DEFAULT_MIN_SCORE), crop, [kit[name]])
            right += int((score[kit[name].item_id] >= DEFAULT_MIN_SCORE) == worn)
        result[name] = right / len(test)
        logger.info(
            "%s: current model %.0f%% right on %d held-out pictures", name, result[name] * 100, len(test)
        )
    MODELS.mkdir(parents=True, exist_ok=True)
    BASELINE.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return 0


def smoke_set() -> tuple[list[dict[str, Any]], dict[str, bytes]]:
    """Made-up pictures: a yellow block on the head area means the helmet is worn."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(0)
    item = {"id": "smoke-helmet", "name": "Helmet", "body_area": "head", "words": "helmet."}
    samples, files = [], {}
    for n in range(2 * SMOKE_PER_CLASS):
        worn = n % 2 == 0
        picture = rng.integers(0, 120, (SMOKE_SIDE, SMOKE_SIDE, 3), dtype=np.uint8)
        if worn:
            picture[10:70, 80:176] = (230, 200, 30)
        buffer = io.BytesIO()
        Image.fromarray(picture).save(buffer, format="JPEG")
        name = f"images/smoke-{n}.jpg"
        files[name] = buffer.getvalue()
        box = {"cut": {"x1": 0.0, "y1": 0.0, "x2": 1.0, "y2": 1.0}, "frame": None}
        samples.append(
            {"id": f"smoke-{n}", "file": name, "box": box, "labels": {item["id"]: "yes" if worn else "no"}}
        )
    return [item], {**files, "__samples__": json.dumps(samples).encode()}


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--zip", type=Path, help="export zip from the Training screen")
    p.add_argument("--baseline", action="store_true", help="measure the current model (main .venv)")
    p.add_argument("--smoke", action="store_true", help="train on made-up pictures to check the pipeline")
    args = p.parse_args(argv)
    if not args.smoke and args.zip is None:
        p.error("give --zip or --smoke")
    items, files = smoke_set() if args.smoke else load_zip(args.zip)
    return run_baseline(items, files) if args.baseline else run_training(items, files)


if __name__ == "__main__":
    sys.exit(main())
