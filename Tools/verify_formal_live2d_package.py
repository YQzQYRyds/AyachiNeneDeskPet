#!/usr/bin/env python3
"""Re-open every formal package artifact and write an evidence-based QA result."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops


VALID_STATUSES = {"complete", "failed", "review_required", "not_started"}
EXPECTED_EXPRESSIONS = {
    "Neutral", "Happy", "Angry", "Sad", "Surprised", "Embarrassed",
    "EyesClosed", "SmileEyesClosed", "MouthOpen", "SmallO",
}
EXPECTED_MOVEMENTS = {
    "eyeball_move", "eyes_closed", "mouth_open", "brow_move", "bang_sway",
    "long_hair_sway", "arm_raise_l", "arm_raise_r", "elbow_bend",
    "wrist_rotate", "legs_apart", "knee_bend", "skirt_sway", "body_tilt",
}


def digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest().upper()


def read_image(path: Path) -> Image.Image:
    with Image.open(path) as image:
        image.load()
        return image.copy()


def alpha_count(image: Image.Image) -> int:
    alpha = image.convert("RGBA").getchannel("A")
    return sum(value > 0 for value in alpha.getdata())


def fail_bucket(bucket: list[str], condition: bool, message: str) -> None:
    if condition:
        bucket.append(message)


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: verify_formal_live2d_package.py <version-root>")
    root = Path(sys.argv[1]).resolve()
    metadata_root = root / "07_metadata"
    manifest_path = metadata_root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    layers: list[dict[str, Any]] = manifest["layers"]
    failures: list[str] = []
    warnings: list[str] = []

    # Import the builder's canonical 145 + 27 definitions instead of allowing
    # a generated manifest to define its own expected list.
    sys.path.insert(0, str(root.parents[2] / "Tools"))
    import build_live2d_formal_package as builder  # type: ignore

    expected_specs = builder.build_specs()
    expected_names = [spec.layer_id for spec in expected_specs]
    actual_names = [entry["layer_id"] for entry in layers]
    fail_bucket(failures, len(expected_specs) != 172, "canonical_spec_count_not_172")
    fail_bucket(failures, actual_names != expected_names, "manifest_layer_order_or_names_do_not_match_canonical_specs")
    fail_bucket(failures, len(set(actual_names)) != len(actual_names), "duplicate_manifest_layer_names")
    fail_bucket(failures, len(layers) != 172, "manifest_layer_count_not_172")

    preflight = json.loads((metadata_root / "preflight.json").read_text(encoding="utf-8"))
    fail_bucket(failures, preflight.get("source_readable") is not True, "preflight_source_not_readable")
    fail_bucket(failures, preflight.get("output_writable") is not True, "preflight_output_not_writable")
    fail_bucket(failures, preflight.get("preflight_status") not in {"passed", "passed_with_requested_path_pending"}, "preflight_failed")
    source_path = Path(manifest["source_path"])
    fail_bucket(failures, not source_path.is_file(), "source_path_missing_at_final_validation")
    if source_path.is_file():
        fail_bucket(failures, digest(source_path) != manifest["source_sha256"], "source_sha256_changed")
        reference_source = root / "00_reference" / "source.png"
        fail_bucket(failures, not reference_source.is_file() or digest(reference_source) != manifest["source_sha256"], "reference_source_hash_mismatch")

    required_reference_files = [
        "source.png", "master_cutout.png", "color_reference.png", "anchor_reference.png",
        "visible_region_reference.png", "occlusion_map.png", "lineart_reference.png",
    ]
    for name in required_reference_files:
        path = root / "00_reference" / name
        fail_bucket(failures, not path.is_file(), f"missing_reference:{name}")
        if path.is_file():
            try:
                image = read_image(path)
                fail_bucket(failures, image.size != (1024, 1536), f"reference_size_invalid:{name}")
            except Exception as exc:
                failures.append(f"reference_unreadable:{name}:{type(exc).__name__}")

    required_manifest_fields = {
        "layer_id", "chinese_name", "group", "parent", "z_order", "canvas_width", "canvas_height",
        "bbox_x", "bbox_y", "bbox_width", "bbox_height", "trim_offset_x", "trim_offset_y",
        "pivot_x", "pivot_y", "default_visible", "expression_variant", "action_variant",
        "source_visible_region", "occlusion_fill_description", "occlusion_confidence",
        "overlap_margin_px", "recommended_deformer", "recommended_parameters", "aligned_png_path",
        "trimmed_png_path", "contour_path", "generation_model", "generation_task_id", "seed",
        "retry_count", "qa_status", "review_notes",
    }
    layer_results: list[dict[str, Any]] = []
    for entry in layers:
        name = entry["layer_id"]
        missing_fields = sorted(required_manifest_fields - set(entry))
        fail_bucket(failures, bool(missing_fields), f"missing_fields:{name}:{','.join(missing_fields)}")
        fail_bucket(failures, entry.get("qa_status") not in VALID_STATUSES, f"invalid_qa_status:{name}")
        aligned_path = root / entry["aligned_png_path"]
        trimmed_path = root / entry["trimmed_png_path"]
        contour_path = root / entry["contour_path"]
        visible_path = root / entry["source_visible_region"]
        for path, label in ((aligned_path, "aligned"), (trimmed_path, "trimmed"), (contour_path, "contour"), (visible_path, "visible")):
            fail_bucket(failures, not path.is_file(), f"missing_{label}:{name}")
        result = {"layer_id": name, "status": entry.get("qa_status"), "errors": []}
        if all(path.is_file() for path in (aligned_path, trimmed_path, contour_path, visible_path)):
            try:
                aligned = read_image(aligned_path).convert("RGBA")
                trimmed = read_image(trimmed_path).convert("RGBA")
                contour = read_image(contour_path).convert("RGB")
                visible = read_image(visible_path).convert("L")
                fail_bucket(result["errors"], aligned.size != (1024, 1536), "aligned_size")
                fail_bucket(result["errors"], contour.size != (1024, 1536), "contour_size")
                fail_bucket(result["errors"], visible.size != (1024, 1536), "visible_mask_size")
                fail_bucket(result["errors"], alpha_count(aligned) == 0, "aligned_alpha_empty")
                expected_trim_size = (int(entry["trim_width"]), int(entry["trim_height"]))
                fail_bucket(result["errors"], trimmed.size != expected_trim_size, "trim_size_manifest_mismatch")
                bbox = aligned.getchannel("A").getbbox()
                expected_bbox = (
                    int(entry["bbox_x"]), int(entry["bbox_y"]),
                    int(entry["bbox_x"]) + int(entry["bbox_width"]),
                    int(entry["bbox_y"]) + int(entry["bbox_height"]),
                )
                fail_bucket(result["errors"], bbox != expected_bbox, "bbox_manifest_mismatch")
                restored = Image.new("RGBA", (1024, 1536), (0, 0, 0, 0))
                restored.alpha_composite(trimmed, (int(entry["trim_offset_x"]), int(entry["trim_offset_y"])))
                fail_bucket(result["errors"], ImageChops.difference(restored, aligned).getbbox() is not None, "trim_restore_mismatch")
                # The contour is the authoritative alpha boundary.  It is
                # written in RGB black/white/AA, so all channels must agree.
                contour_channels = contour.split()
                fail_bucket(result["errors"], ImageChops.difference(contour_channels[0], contour_channels[1]).getbbox() is not None, "contour_not_grayscale")
                fail_bucket(result["errors"], ImageChops.difference(contour_channels[1], contour_channels[2]).getbbox() is not None, "contour_not_grayscale")
                contour_alpha = contour_channels[0]
                fail_bucket(result["errors"], ImageChops.difference(contour_alpha, aligned.getchannel("A")).getbbox() is not None, "contour_alpha_mismatch")
                fail_bucket(result["errors"], aligned.getchannel("A").getbbox() is None, "aligned_bbox_empty")
                fail_bucket(result["errors"], entry.get("default_visible") is True and entry.get("expression_variant") not in (None, "normal"), "non_normal_layer_default_visible")
            except Exception as exc:
                result["errors"].append(f"read_or_check_error:{type(exc).__name__}:{exc}")
        if result["errors"]:
            failures.extend(f"{name}:{error}" for error in result["errors"])
        layer_results.append(result)

    expression_dir = root / "06_previews" / "expressions"
    movement_dir = root / "06_previews" / "movement_checks"
    actual_expressions = {path.stem for path in expression_dir.glob("*.png")}
    actual_movements = {path.stem for path in movement_dir.glob("*.png")}
    fail_bucket(failures, actual_expressions != EXPECTED_EXPRESSIONS, "expression_preview_set_mismatch")
    fail_bucket(failures, actual_movements != EXPECTED_MOVEMENTS, "movement_preview_set_mismatch")
    for path in sorted(expression_dir.glob("*.png")) + sorted(movement_dir.glob("*.png")):
        try:
            fail_bucket(failures, read_image(path).size != (1024, 1536), f"preview_size_invalid:{path.name}")
        except Exception as exc:
            failures.append(f"preview_unreadable:{path.name}:{type(exc).__name__}")

    for required in [
        "reconstructed.png", "source_overlay_comparison.png", "visible_difference.png",
        "alpha_seam_check.png", "layer_overview.png", "contour_overview.png",
    ]:
        path = root / "06_previews" / required
        fail_bucket(failures, not path.is_file(), f"missing_preview:{required}")

    psd_validation_path = metadata_root / "psd_validation.json"
    ora_validation_path = metadata_root / "ora_validation.json"
    fail_bucket(failures, not psd_validation_path.is_file(), "missing_psd_validation")
    fail_bucket(failures, not ora_validation_path.is_file(), "missing_ora_validation")
    psd_validation = json.loads(psd_validation_path.read_text(encoding="utf-8")) if psd_validation_path.is_file() else {}
    ora_validation = json.loads(ora_validation_path.read_text(encoding="utf-8")) if ora_validation_path.is_file() else {}
    fail_bucket(failures, psd_validation.get("status") != "passed", "psd_reopen_validation_failed")
    fail_bucket(failures, ora_validation.get("status") != "passed", "ora_reopen_validation_failed")
    fail_bucket(failures, not (root / "AyachiNene_Live2D_Source.psd").is_file(), "psd_missing")
    fail_bucket(failures, not (root / "AyachiNene_Live2D_Source.ora").is_file(), "ora_missing")

    qa_path = metadata_root / "qa_results.json"
    qa = json.loads(qa_path.read_text(encoding="utf-8"))
    status_counts = {status: sum(1 for entry in layers if entry.get("qa_status") == status) for status in VALID_STATUSES}
    reconstruction = qa.get("reconstruction", {})
    reconstruction_review = bool(
        reconstruction.get("missing_core_alpha_pixels", 0)
        or reconstruction.get("extra_core_alpha_pixels", 0)
        or reconstruction.get("visible_difference_pixels_thresholded", 0)
    )
    qa["status_counts"] = status_counts
    qa["formal_validation"] = {
        "status": "passed" if not failures else "failed",
        "layer_file_checks": "passed" if not any(result["errors"] for result in layer_results) else "failed",
        "reconstruction_status": "review_required" if reconstruction_review else "passed",
        "reconstruction_metrics": reconstruction,
        "psd_reopen": psd_validation,
        "ora_reopen": ora_validation,
        "warnings": warnings,
    }
    qa_path.write_text(json.dumps(qa, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if status_counts["failed"] or failures:
        final_status = "FAILED_OUTPUT_VALIDATION" if failures else "PARTIAL_REVIEW_REQUIRED"
    elif status_counts["review_required"]:
        final_status = "PARTIAL_REVIEW_REQUIRED"
    elif status_counts["complete"] == 172:
        final_status = "COMPLETE_BASE_AND_EXTENDED"
    else:
        final_status = "PARTIAL_REVIEW_REQUIRED"
    manifest["formal_outputs"] = {
        "psd_path": "AyachiNene_Live2D_Source.psd",
        "ora_path": "AyachiNene_Live2D_Source.ora",
        "psd_validation_path": "07_metadata/psd_validation.json",
        "ora_validation_path": "07_metadata/ora_validation.json",
    }
    manifest["final_validation"] = {
        "status": final_status,
        "formal_failures": len(failures),
        "reconstruction_status": "review_required" if reconstruction_review else "passed",
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report_lines = [
        "# AyachiNene Live2D 素材包最终报告",
        "",
        f"- 实际输出版本：`{root.name}`",
        f"- 输入图片 SHA-256：`{manifest['source_sha256']}`",
        f"- 基础目标图层数：145；扩展目标图层数：27；实际图层数：{len(layers)}",
        f"- complete：{status_counts['complete']}；failed：{status_counts['failed']}；review_required：{status_counts['review_required']}",
        f"- PSD 重新打开：`{psd_validation.get('status', 'missing')}`；ORA 重新打开：`{ora_validation.get('status', 'missing')}`",
        f"- 重建图结构验证：`{'passed' if not failures else 'failed'}`；源图可见像素差异阈值检查：`{'review_required' if reconstruction_review else 'passed'}`（missing={reconstruction.get('missing_core_alpha_pixels', 0)}，extra={reconstruction.get('extra_core_alpha_pixels', 0)}，thresholded_diff={reconstruction.get('visible_difference_pixels_thresholded', 0)}）；表情预览：10 组；运动兼容性静态检查：14 组",
        f"- 分层文件重新读取验证：`{'passed' if not any(result['errors'] for result in layer_results) else 'failed'}`",
        f"- 基础 145 层交付标准：`{'满足文件与读取要求，但含 review_required' if status_counts['review_required'] == 0 else '未满足，存在 review_required'}`",
        "- 高级扩展交付标准：未声明完成；扩展补全和替换层仍需人工复核。",
        "- 已知限制：未制作 Cubism ArtMesh、变形器正式绑定、物理、动作、表情文件或 moc3；隐藏区域是基于母图的合理推断，不代表官方隐藏设计；PSD 为 RGB/8-bit，源流程按 sRGB 处理，当前 ag-psd 写入路径未嵌入 ICC payload。",
        f"- 失败证据数量：{len(failures)}",
        f"- 最终结论：`{final_status}`",
        "",
    ]
    if failures:
        report_lines.extend(["## 验证失败或阻断项", "", *[f"- `{failure}`" for failure in failures[:80]], ""])
    review_layers = [entry["layer_id"] for entry in layers if entry.get("qa_status") == "review_required"]
    report_lines.extend(["## review_required 图层", "", *(f"- `{name}`" for name in review_layers), ""])
    (root / "FINAL_REPORT.md").write_text("\n".join(report_lines), encoding="utf-8")

    print(json.dumps({
        "root": str(root),
        "status": final_status,
        "layer_count": len(layers),
        "status_counts": status_counts,
        "formal_failures": len(failures),
        "psd": psd_validation.get("status"),
        "ora": ora_validation.get("status"),
    }, ensure_ascii=False))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
