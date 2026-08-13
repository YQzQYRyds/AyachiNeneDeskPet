# AyachiNene See-through Live2D layers (seed 2026)

这是使用 `shitagaki-lab/see-through` 对同一张源图生成的候选版本。除随机种子外，参数与 seed 42 版本一致，方便比较遮挡补绘和细节差异。

## 内容

- `AyachiNene-SeeThrough-1024.psd`：包含 20 个带透明通道的 PSD 图层。
- `Layers/`：从 PSD 导出的全画布 1024×1024 RGBA PNG。
- `Preview/`：合成预览和分层缩略图。
- `Raw/inference/`：see-through 原始输出，便于复核或再次整理。
- `manifest.json`：源图、推理参数、哈希和 QA 记录。

源图为 1024×1536，按正方形画布规则处理为 1024×1024；不要单独裁剪 `Layers/` PNG，否则会丢失它们与 PSD 的坐标关系。

The model output did not produce a separate `footwear` layer; the shoes remain in `legwear`/the composite. This material is not rigged with Cubism parameters yet; it is not a finished `.cmo3`/`.model3.json`.

- see-through commit: `58a1cb11d13f85acec9bbddb8cd4b6487843d4cf`
- seed: `2026`
