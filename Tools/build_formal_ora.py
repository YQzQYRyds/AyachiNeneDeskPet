#!/usr/bin/env python3
"""Write and re-open an OpenRaster backup for a formal Live2D package."""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image


def node(name: str, path: str) -> dict:
    return {"name": name, "path": path, "groups": {}, "layers": []}


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: build_formal_ora.py <version-root>")
    root = Path(sys.argv[1]).resolve()
    manifest = json.loads((root / "07_metadata" / "manifest.json").read_text(encoding="utf-8"))
    layers = sorted(manifest["layers"], key=lambda entry: int(entry["z_order"]))
    ora_path = root / "AyachiNene_Live2D_Source.ora"
    tree = node("Root", "Root")
    nodes = {"Root": tree}
    for entry in layers:
        parts = [part for part in str(entry["parent"]).split("/") if part]
        if not parts or parts[0] != "Root":
            raise RuntimeError(f"unexpected parent path: {entry['parent']}")
        current = tree
        current_path = "Root"
        for part in parts[1:]:
            current_path = f"{current_path}/{part}"
            if part not in current["groups"]:
                current["groups"][part] = node(part, current_path)
                nodes[current_path] = current["groups"][part]
            current = current["groups"][part]
        current["layers"].append(entry)

    data_names: dict[str, str] = {}

    def append_stack(parent: ET.Element, current: dict) -> None:
        child_items = []
        for group in current["groups"].values():
            group_entries = list(group["layers"])
            values = [int(entry["z_order"]) for entry in group_entries]
            for nested in group["groups"].values():
                values.extend(int(entry["z_order"]) for entry in nested["layers"])
            child_items.append((min(values) if values else 2**31, group))
        for _, group in sorted(child_items, key=lambda item: item[0]):
            group_element = ET.SubElement(parent, "stack", {"name": group["name"], "opacity": "1.0"})
            append_stack(group_element, group)
        for entry in sorted(current["layers"], key=lambda item: int(item["z_order"])):
            serial = len(data_names) + 1
            data_name = f"data/layer_{serial:04d}.png"
            data_names[data_name] = entry["trimmed_png_path"]
            attrs = {
                "name": entry["layer_id"],
                "src": data_name,
                "x": str(int(entry["trim_offset_x"])),
                "y": str(int(entry["trim_offset_y"])),
                "opacity": "1.0",
                "visibility": "visible" if entry["default_visible"] else "hidden",
                "composite-op": "svg:src-over",
            }
            ET.SubElement(parent, "layer", attrs)

    image = ET.Element("image", {"version": "0.0.1", "w": "1024", "h": "1536"})
    root_stack = ET.SubElement(image, "stack", {"name": "Root", "opacity": "1.0"})
    append_stack(root_stack, tree)
    stack_xml = ET.tostring(image, encoding="utf-8", xml_declaration=True)

    with zipfile.ZipFile(ora_path, "w") as archive:
        archive.writestr("mimetype", "image/openraster", compress_type=zipfile.ZIP_STORED)
        archive.writestr("stack.xml", stack_xml, compress_type=zipfile.ZIP_DEFLATED)
        archive.write(root / "06_previews" / "reconstructed.png", "mergedimage.png", compress_type=zipfile.ZIP_DEFLATED)
        for data_name, relative in data_names.items():
            archive.write(root / relative, data_name, compress_type=zipfile.ZIP_DEFLATED)

    expected_names = [entry["layer_id"] for entry in layers]
    with zipfile.ZipFile(ora_path, "r") as archive:
        names = archive.namelist()
        if not names or names[0] != "mimetype" or archive.read("mimetype") != b"image/openraster":
            raise RuntimeError("ORA mimetype is missing or not first")
        reopened_root = ET.fromstring(archive.read("stack.xml"))
        reopened_layers = list(reopened_root.iter("layer"))
        actual_names = [layer.attrib["name"] for layer in reopened_layers]
        missing = [name for name in expected_names if name not in actual_names]
        unexpected = [name for name in actual_names if name not in expected_names]
        duplicate = sorted({name for name in actual_names if actual_names.count(name) > 1})
        missing_data = [layer.attrib["src"] for layer in reopened_layers if layer.attrib["src"] not in names]
        bad_pngs: list[str] = []
        for layer in reopened_layers:
            with archive.open(layer.attrib["src"]) as stream:
                with Image.open(stream) as image_data:
                    image_data.load()
                    if image_data.mode != "RGBA" or image_data.getbbox() is None:
                        bad_pngs.append(layer.attrib["name"])
        validation = {
            "status": "passed" if len(actual_names) == len(expected_names) and not missing and not unexpected and not duplicate and not missing_data and not bad_pngs else "failed",
            "path": ora_path.name,
            "bytes": ora_path.stat().st_size,
            "zip_entries": len(names),
            "layer_count": len(actual_names),
            "expected_layer_count": len(expected_names),
            "missing": missing,
            "unexpected": unexpected,
            "duplicate_names": duplicate,
            "missing_data": missing_data,
            "bad_pngs": bad_pngs,
        }
    (root / "07_metadata" / "ora_validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if validation["status"] != "passed":
        raise RuntimeError(f"ORA validation failed: {validation}")
    print(json.dumps(validation, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
