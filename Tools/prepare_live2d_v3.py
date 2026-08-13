#!/usr/bin/env python3
"""Extract and assemble the V3 Ayachi Nene Live2D source artwork.

The V3 source atlases use a flat green screen and were generated against one
authoritative neutral master.  This script reconstructs antialiased alpha,
splits each atlas into stable reading-order components and can assemble a
layered preview/PSD once the placement table is finalized.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


@dataclass(frozen=True)
class Component:
    index: int
    file: str
    left: int
    top: int
    right: int
    bottom: int
    area: int


@dataclass(frozen=True)
class LayerSpec:
    name: str
    source: str
    x: int
    y: int
    scale_x: float = 1.0
    scale_y: float = 1.0
    rotation: float = 0.0
    visible: bool = True


MODEL_LAYERS: tuple[LayerSpec, ...] = (
    # Back to front.  The placement follows AyachiNene-master.png.
    LayerSpec("BackHair", "hair/hair-02.png", 264, 74, 0.82, 0.82),
    # The atlas tails are authored from the character's point of view, so the
    # right-shaped island belongs on screen-left and vice versa.
    LayerSpec("LongHairL", "hair/hair-06.png", 210, 320, 0.80, 0.80),
    LayerSpec("LongHairR", "hair/hair-05.png", 657, 320, 0.80, 0.80),
    LayerSpec("LegL", "body/body-06.png", 389, 850, 0.92, 1.04),
    LayerSpec("LegR", "body/body-07.png", 520, 850, 0.92, 1.04),
    LayerSpec("Skirt", "body/body-08.png", 349, 692, 0.66, 0.49),
    # The first atlas sleeve slopes toward screen-right, so it belongs on the
    # screen-right side; swapping the pair keeps shoulders and cuffs aligned.
    LayerSpec("ArmL", "body/body-03.png", 300, 419, 0.55, 0.85),
    LayerSpec("ArmR", "body/body-02.png", 634, 419, 0.55, 0.85),
    LayerSpec("Torso", "body/body-01.png", 367, 400, 0.86, 0.67),
    LayerSpec("HandL", "body/body-04.png", 305, 767, 0.65, 0.52),
    LayerSpec("HandR", "body/body-05.png", 669, 767, 0.65, 0.52),
    LayerSpec("Face", "face/face-01.png", 381, 150, 0.52, 0.52),
    LayerSpec("EyeL", "face/face-02.png", 414, 274, 0.34, 0.34),
    LayerSpec("EyeR", "face/face-03.png", 542, 274, 0.34, 0.34),
    LayerSpec(
        "EyeClosedL",
        "face/face-04.png",
        414,
        296,
        0.34,
        0.34,
        visible=False,
    ),
    LayerSpec(
        "EyeClosedR",
        "face/face-05.png",
        542,
        296,
        0.34,
        0.34,
        visible=False,
    ),
    LayerSpec("BrowL", "face/face-06.png", 410, 249, 0.36, 0.36),
    LayerSpec("BrowR", "face/face-07.png", 543, 249, 0.36, 0.36),
    LayerSpec("MouthNeutral", "face/face-08.png", 500, 354, 0.45, 0.45),
    LayerSpec(
        "MouthSurprised",
        "face/face-09.png",
        498,
        348,
        0.38,
        0.38,
        visible=False,
    ),
    LayerSpec(
        "MouthSmile",
        "face/face-10.png",
        493,
        352,
        0.45,
        0.45,
        visible=False,
    ),
    LayerSpec(
        "MouthAngry",
        "face/face-11.png",
        500,
        352,
        0.45,
        0.45,
        visible=False,
    ),
    LayerSpec("SideHairL", "hair/hair-03.png", 342, 260, 0.65, 0.65),
    LayerSpec("SideHairR", "hair/hair-04.png", 614, 260, 0.65, 0.65),
    LayerSpec("Bangs", "hair/hair-01.png", 331, 63, 0.97, 0.97),
    LayerSpec("Ahoge", "hair/hair-07.png", 379, 42, 0.90, 0.90),
)

HEAD_LAYER_NAMES = {
    "BackHair",
    "LongHairL",
    "LongHairR",
    "Face",
    "EyeL",
    "EyeR",
    "EyeClosedL",
    "EyeClosedR",
    "BrowL",
    "BrowR",
    "MouthNeutral",
    "MouthSurprised",
    "MouthSmile",
    "MouthAngry",
    "SideHairL",
    "SideHairR",
    "Bangs",
    "Ahoge",
}
HEAD_SCALE = 1.12
HEAD_ANCHOR = (512, 432)


def estimate_key(source: Image.Image) -> np.ndarray:
    rgb = np.asarray(source.convert("RGB"), dtype=np.float32)
    border = np.concatenate(
        (rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]),
        axis=0,
    )
    return np.median(border, axis=0)


def recover_from_key(source: Image.Image) -> tuple[Image.Image, tuple[int, int, int]]:
    """Recover RGBA while keeping pale hair and purple eye edges clean."""

    rgb = np.asarray(source.convert("RGB"), dtype=np.float32)
    key = estimate_key(source)
    distance = np.max(np.abs(rgb - key), axis=2) / 255.0

    # The generated background has a small amount of JPEG-like variation.
    # Estimate coverage from colour distance, then mark only pixels surrounded
    # by foreground as fully opaque.  Boundary pixels are unmatted from the
    # measured key colour; this removes the neon-green fringe from black lines
    # and pale hair instead of merely making the fringe translucent.
    noise_floor = 0.045
    alpha = np.clip((distance - noise_floor) / (1.0 - noise_floor), 0.0, 1.0)
    visible = distance > noise_floor
    interior = ndimage.binary_erosion(
        visible,
        structure=np.ones((3, 3), dtype=bool),
        iterations=2,
        border_value=0,
    )
    alpha[interior] = 1.0

    recovered = np.zeros_like(rgb)
    nonzero = alpha > 0.001
    edge = nonzero & ~interior
    recovered[interior] = rgb[interior]
    recovered[edge] = (
        rgb[edge] - (1.0 - alpha[edge, None]) * key[None, :]
    ) / np.maximum(alpha[edge, None], 0.001)
    recovered = np.clip(recovered, 0.0, 255.0)
    rgba = np.dstack((recovered, alpha[..., None] * 255.0)).astype(np.uint8)
    key_rgb = tuple(int(round(value)) for value in key)
    return Image.fromarray(rgba, "RGBA"), key_rgb


def extract_components(
    cleaned: Image.Image,
    prefix: str,
    parts_dir: Path,
    minimum_area: int,
) -> list[Component]:
    rgba = np.asarray(cleaned)
    mask = rgba[..., 3] >= 10
    mask = ndimage.binary_closing(mask, structure=np.ones((3, 3), dtype=bool))
    labels, _ = ndimage.label(mask, structure=np.ones((3, 3), dtype=bool))
    slices = ndimage.find_objects(labels)

    found: list[tuple[int, tuple[int, int, int, int], int]] = []
    for label_index, region in enumerate(slices, start=1):
        if region is None:
            continue
        ys, xs = region
        area = int(np.count_nonzero(labels[region] == label_index))
        if area < minimum_area:
            continue
        found.append(
            (label_index, (xs.start, ys.start, xs.stop, ys.stop), area)
        )

    found.sort(key=lambda item: (item[1][1], item[1][0]))
    parts_dir.mkdir(parents=True, exist_ok=True)
    for stale_part in parts_dir.glob(f"{prefix}-*.png"):
        stale_part.unlink()

    components: list[Component] = []
    for output_index, (label_index, bounds, area) in enumerate(found, start=1):
        left, top, right, bottom = bounds
        local_labels = labels[top:bottom, left:right]
        local_mask = local_labels == label_index
        crop = np.asarray(cleaned.crop(bounds)).copy()
        crop[~local_mask] = 0

        filename = f"{prefix}-{output_index:02d}.png"
        Image.fromarray(crop, "RGBA").save(parts_dir / filename)
        components.append(
            Component(
                index=output_index,
                file=filename,
                left=left,
                top=top,
                right=right,
                bottom=bottom,
                area=area,
            )
        )

    return components


def transform_layer(image: Image.Image, spec: LayerSpec) -> Image.Image:
    width = max(1, round(image.width * spec.scale_x))
    height = max(1, round(image.height * spec.scale_y))
    transformed = image.resize((width, height), Image.Resampling.LANCZOS)
    if spec.rotation:
        transformed = transformed.rotate(
            spec.rotation,
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )
    return transformed


def assemble_model(extracted_dir: Path, layers_dir: Path) -> None:
    canvas_size = (1024, 1536)
    model_dir = layers_dir / "Model"
    model_dir.mkdir(parents=True, exist_ok=True)
    for stale_part in model_dir.glob("*.png"):
        stale_part.unlink()

    preview = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    layout: list[dict[str, object]] = []

    for spec in MODEL_LAYERS:
        placed = spec
        if spec.name in HEAD_LAYER_NAMES:
            anchor_x, anchor_y = HEAD_ANCHOR
            placed = replace(
                spec,
                x=round(anchor_x + (spec.x - anchor_x) * HEAD_SCALE),
                y=round(anchor_y + (spec.y - anchor_y) * HEAD_SCALE),
                scale_x=spec.scale_x * HEAD_SCALE,
                scale_y=spec.scale_y * HEAD_SCALE,
            )

        source_path = extracted_dir / placed.source
        if not source_path.is_file():
            raise FileNotFoundError(source_path)
        with Image.open(source_path) as source:
            transformed = transform_layer(source.convert("RGBA"), placed)

        transformed.save(model_dir / f"{placed.name.lower()}.png")
        if placed.visible:
            preview.alpha_composite(transformed, (placed.x, placed.y))
        layout.append(
            {
                **asdict(placed),
                "width": transformed.width,
                "height": transformed.height,
            }
        )

    preview_path = layers_dir / "AyachiNene-preview.png"
    preview.save(preview_path)
    layout_path = layers_dir / "layout.json"
    layout_path.write_text(
        json.dumps(
            {
                "canvasWidth": canvas_size[0],
                "canvasHeight": canvas_size[1],
                "layers": layout,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"preview: {preview_path}")
    print(f"layout: {layout_path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=Path(
            "Assets/Characters/AyachiNene/Live2D/V3/SourceAtlases"
        ),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(
            "Assets/Characters/AyachiNene/Live2D/V3/Layers/Extracted"
        ),
    )
    parser.add_argument("--minimum-area", type=int, default=70)
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, object] = {"atlases": {}}

    for prefix in ("face", "hair", "body"):
        source_path = args.source_dir / f"{prefix}-atlas-green.png"
        if not source_path.is_file():
            raise FileNotFoundError(source_path)

        alpha_path = args.source_dir / f"{prefix}-atlas-alpha.png"
        if alpha_path.is_file():
            with Image.open(alpha_path) as source:
                cleaned = source.convert("RGBA")
            key_rgb: tuple[int, int, int] | None = None
        else:
            with Image.open(source_path) as source:
                cleaned, key_rgb = recover_from_key(source)

        cleaned_path = args.output_dir / f"{prefix}-atlas-clean.png"
        cleaned.save(cleaned_path)
        components = extract_components(
            cleaned,
            prefix,
            args.output_dir / prefix,
            args.minimum_area,
        )
        manifest["atlases"][prefix] = {
            "source": source_path.as_posix(),
            "alphaSource": alpha_path.as_posix() if alpha_path.is_file() else None,
            "keyColor": (
                "#{:02x}{:02x}{:02x}".format(*key_rgb)
                if key_rgb is not None
                else None
            ),
            "width": cleaned.width,
            "height": cleaned.height,
            "cleaned": cleaned_path.name,
            "components": [asdict(component) for component in components],
        }
        print(f"{prefix}: {len(components)} components")

    manifest_path = args.output_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"manifest: {manifest_path}")
    assemble_model(args.output_dir, args.output_dir.parent)


if __name__ == "__main__":
    main()
