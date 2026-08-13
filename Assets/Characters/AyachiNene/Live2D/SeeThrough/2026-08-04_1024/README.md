# AyachiNene See-through Live2D 分层素材

这是用 `shitagaki-lab/see-through` 从 `已生成图像 1.png` 自动拆出的第一版素材，保留在独立版本目录中，不覆盖工程现有的 `Live2D/V3` 资产。

## 文件

- `AyachiNene-SeeThrough-1024.psd`：主交付文件，包含 20 个带透明通道的 PSD 图层。
- `Layers/`：从 PSD 导出的 20 个全画布 RGBA PNG；所有 PNG 都是 1024×1024，坐标可直接对齐回 PSD。
- `Layers/layer-index.json`：PSD 图层名、顺序、边界框与 PNG 文件的对应表。
- `Preview/`：PSD 合成预览和分层缩略图。
- `Raw/inference/`：see-through 原始输出，包括透明层、深度图、中间图和深度版 PSD，便于后续复核或重新拆分。

## 当前拆分结果

已得到后发到前的头发、身体、左右手臂、颈部、上衣、裙子、脸、鼻子、嘴、左右眉、眼白、虹膜和睫毛层。`footwear.png` 在本次推理中为空，鞋子仍随 `legwear`/合成结果保留；如果要独立控制鞋子，需要在 PSD 中再手工分离一次。

see-through 会补绘单图中被遮挡的区域，因此这些层适合作为 Live2D 原画起点，但还不是已经绑定参数的 `.cmo3`/`.model3.json`：导入 Cubism 前仍应检查头发遮挡、手指、袖口、眼睛边缘，并制作网格、变形器、物理和表情参数。

## 推理记录

- 项目：<https://github.com/shitagaki-lab/see-through>
- 仓库提交：`58a1cb11d13f85acec9bbddb8cd4b6487843d4cf`
- 模式：NF4，分辨率 1024，深度分辨率 640，30 步，seed 42，关闭 CPU/group offload
- 运行环境：Python 3.12，Torch `2.8.0+cu128`，RTX 5060 Ti 16GB
- 运行统计：LayerDiff 358.7 秒，Marigold 15.6 秒，PSD 3.7 秒，总计 540.6 秒，峰值显存约 5.35GB

注意：项目会把原图按正方形画布处理，所以本次源图 1024×1536 被放入 1024×1024 画布；不要单独裁剪 `Layers/` PNG，否则会丢失它们与 PSD 的坐标关系。

