#!/usr/bin/env python3
"""Prepare generated chroma-key atlases for Live2D Cubism import.

The image generator deliberately renders parts over #ff00ff.  Simply deleting
magenta pixels leaves a pink halo and can also damage Nene's purple irises.
This tool reconstructs partially covered edge pixels, extracts connected
components, and records their bounds so the final layered PSD can be assembled
deterministically.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage
from pytoshop import enums
from pytoshop.image_data import ImageData
from pytoshop.user.nested_layers import Image as PsdImage
from pytoshop.user.nested_layers import nested_layers_to_psd


MAGENTA = np.array([255.0, 0.0, 255.0], dtype=np.float32)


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
    scale: float = 1.0
    rotation: float = 0.0
    visible: bool = True


def recover_from_magenta(source: Image.Image) -> Image.Image:
    """Recover an RGBA foreground from an opaque magenta composite.

    Edge alpha is estimated from the largest RGB distance to the key colour.
    Opaque interiors are detected with a neighbourhood minimum so saturated
    purple details stay opaque instead of being mistaken for key spill.
    """

    rgb = np.asarray(source.convert("RGB"), dtype=np.float32)
    distance = np.max(np.abs(rgb - MAGENTA), axis=2) / 255.0

    # Generated "flat" backgrounds still contain a subtle 7-31 level colour
    # variation.  Values above 0.45 are reliably real artwork, including the
    # darkest purple iris pixels.  The band in between is the antialiased edge.
    transparent_edge = 0.14
    opaque_edge = 0.45
    alpha = np.clip(
        (distance - transparent_edge) / (opaque_edge - transparent_edge),
        0.0,
        1.0,
    )
    visible = alpha > 0.0
    solid = distance >= opaque_edge

    # Keep the generator's original colours for solid artwork.  For edge pixels,
    # copy the colour of the nearest solid pixel and let alpha provide the
    # smoothing.  This avoids both the green shift in purple irises and a
    # magenta fringe on pale hair.
    recovered = rgb.copy()
    if np.any(solid):
        _, nearest = ndimage.distance_transform_edt(
            ~solid,
            return_distances=True,
            return_indices=True,
        )
        edge = visible & ~solid
        recovered[edge] = rgb[nearest[0][edge], nearest[1][edge]]

    # Fully transparent RGB is cleared to avoid hidden colour pollution.
    recovered[~visible] = 0.0
    rgba = np.dstack((recovered, alpha[..., None] * 255.0)).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def extract_components(
    cleaned: Image.Image,
    prefix: str,
    parts_dir: Path,
    minimum_area: int,
) -> list[Component]:
    rgba = np.asarray(cleaned)
    mask = rgba[..., 3] >= 10

    # Join tiny antialias gaps without merging spatially separated atlas items.
    mask = ndimage.binary_closing(mask, structure=np.ones((3, 3), dtype=bool))
    labels, count = ndimage.label(mask, structure=np.ones((3, 3), dtype=bool))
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

    # Atlas reading order makes manual naming and future regeneration stable.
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


MODEL_LAYERS: tuple[LayerSpec, ...] = (
    # Back to front.  Alternate facial layers are imported but hidden.
    # The head group is deliberately smaller than the first draft.  The source
    # atlases are kept intact; changing only placement/scale preserves every
    # independently riggable part while giving Nene a less top-heavy silhouette.
    LayerSpec("BackHair", "hair/hair-03.png", 313, 209, 0.71),
    LayerSpec("LongHairL", "hair/hair-04.png", 203, 375, 0.78),
    LayerSpec("LongHairR", "hair/hair-05.png", 632, 375, 0.78),
    LayerSpec("LegL", "body/body-08.png", 407, 1040, 0.95),
    LayerSpec("LegR", "body/body-09.png", 520, 1040, 0.95),
    LayerSpec("Skirt", "body/body-05.png", 325, 900, 1.00),
    LayerSpec("Torso", "body/body-01.png", 333, 620, 0.92),
    # Both wrists are centered under their sleeve cuffs.  In particular the
    # image-right hand is enlarged and moved inward so it no longer floats.
    LayerSpec("HandL", "body/body-06.png", 300, 870, 0.70, -2.0),
    LayerSpec("HandR", "body/body-07.png", 668, 869, 0.68, 2.0),
    LayerSpec("Face", "face/face-01.png", 325, 299, 0.76),
    LayerSpec("EyeL", "face/face-04.png", 373, 474, 0.63),
    LayerSpec("EyeR", "face/face-05.png", 558, 474, 0.66),
    LayerSpec("EyeClosedL", "face/face-07.png", 372, 487, 0.60, visible=False),
    LayerSpec("EyeClosedR", "face/face-08.png", 557, 487, 0.59, visible=False),
    LayerSpec("BrowL", "face/face-09.png", 375, 457, 0.66),
    LayerSpec("BrowR", "face/face-10.png", 554, 457, 0.66),
    LayerSpec("MouthNeutral", "face/face-14.png", 499, 576, 0.56),
    LayerSpec(
        "MouthSmile", "face/face-16.png", 486, 576, 0.56, visible=False
    ),
    LayerSpec(
        "MouthAngry", "face/face-15.png", 498, 578, 0.59, visible=False
    ),
    LayerSpec("SideHairL", "hair/hair-07.png", 310, 414, 0.80),
    LayerSpec("SideHairR", "hair/hair-06.png", 631, 414, 0.80),
    LayerSpec("Bangs", "hair/hair-02.png", 342, 213, 0.85),
    LayerSpec("Ahoge", "hair/hair-01.png", 430, 155, 0.66),
)


def transform_layer(image: Image.Image, spec: LayerSpec) -> Image.Image:
    width = max(1, round(image.width * spec.scale))
    height = max(1, round(image.height * spec.scale))
    transformed = image.resize((width, height), Image.Resampling.LANCZOS)
    if spec.rotation:
        transformed = transformed.rotate(
            spec.rotation,
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )
    return transformed


def make_psd_layer(
    name: str,
    image: Image.Image,
    left: int,
    top: int,
    visible: bool,
) -> PsdImage:
    rgba = np.asarray(image.convert("RGBA"), dtype=np.uint8)
    channels = {
        enums.ChannelId.red: rgba[..., 0],
        enums.ChannelId.green: rgba[..., 1],
        enums.ChannelId.blue: rgba[..., 2],
        enums.ChannelId.transparency: rgba[..., 3],
    }
    return PsdImage(
        name=name,
        visible=visible,
        top=int(top),
        left=int(left),
        bottom=int(top + image.height),
        right=int(left + image.width),
        channels=channels,
        color_mode=enums.ColorMode.rgb,
    )


def assemble_model(extracted_dir: Path, output_dir: Path) -> None:
    canvas_size = (1024, 1536)
    output_dir.mkdir(parents=True, exist_ok=True)
    for stale_part in output_dir.glob("*.png"):
        stale_part.unlink()

    preview = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    psd_layers: list[PsdImage] = []
    layout: list[dict[str, object]] = []

    for spec in MODEL_LAYERS:
        source_path = extracted_dir / spec.source
        if not source_path.is_file():
            raise FileNotFoundError(source_path)
        with Image.open(source_path) as source:
            transformed = transform_layer(source.convert("RGBA"), spec)

        safe_name = spec.name.lower()
        transformed.save(output_dir / f"{safe_name}.png")
        psd_layers.append(
            make_psd_layer(
                spec.name,
                transformed,
                spec.x,
                spec.y,
                spec.visible,
            )
        )
        if spec.visible:
            preview.alpha_composite(transformed, (spec.x, spec.y))
        layout.append(
            {
                **asdict(spec),
                "width": transformed.width,
                "height": transformed.height,
            }
        )

    preview_path = output_dir.parent / "AyachiNene-preview.png"
    preview.save(preview_path)
    (output_dir.parent / "layout.json").write_text(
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

    # pytoshop expects the top-most layer first; MODEL_LAYERS is back-to-front.
    psd = nested_layers_to_psd(
        list(reversed(psd_layers)),
        enums.ColorMode.rgb,
        # Cubism Editor is conservative about layered PSD codecs.  Raw PSD
        # channels are larger but import reliably; the earlier ZIP variant was
        # readable by pytoshop yet silently rejected by Cubism 5.3.
        compression=enums.Compression.raw,
        depth=enums.ColorDepth.depth8,
        # pytoshop's implementation consumes this as (width, height).
        size=canvas_size,
    )
    composite = np.asarray(preview.convert("RGB"), dtype=np.uint8)
    psd.image_data = ImageData(
        channels=np.moveaxis(composite, 2, 0),
        compression=enums.Compression.raw,
    )
    psd_path = output_dir.parent / "AyachiNene-Live2D.psd"
    with psd_path.open("wb") as stream:
        psd.write(stream)

    print(f"preview: {preview_path}")
    print(f"psd: {psd_path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=Path("Assets/Characters/AyachiNene/Live2D/SourceAtlases"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("Assets/Characters/AyachiNene/Live2D/Layers/Extracted"),
    )
    parser.add_argument("--minimum-area", type=int, default=80)
    parser.add_argument(
        "--extract-only",
        action="store_true",
        help="Only clean and split atlases; do not assemble the Cubism PSD.",
    )
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, object] = {
        "keyColor": "#ff00ff",
        "atlases": {},
    }

    for prefix in ("face", "hair", "body"):
        source_path = args.source_dir / f"{prefix}-atlas-magenta.png"
        if not source_path.is_file():
            raise FileNotFoundError(source_path)

        with Image.open(source_path) as source:
            cleaned = recover_from_magenta(source)

        cleaned_path = args.output_dir / f"{prefix}-atlas-clean.png"
        cleaned.save(cleaned_path)
        components = extract_components(
            cleaned,
            prefix,
            args.output_dir / prefix,
            args.minimum_area,
        )
        manifest["atlases"][prefix] = {
            "source": str(source_path.as_posix()),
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
    if not args.extract_only:
        assemble_model(
            args.output_dir,
            args.output_dir.parent / "Model",
        )


if __name__ == "__main__":
    main()
