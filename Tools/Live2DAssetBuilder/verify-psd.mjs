import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { initializeCanvas, readPsd } from "ag-psd";

const toolDirectory = path.dirname(fileURLToPath(import.meta.url));
const projectDirectory = path.resolve(toolDirectory, "..", "..");
const defaultLayersDirectory = path.join(
  "Assets",
  "Characters",
  "AyachiNene",
  "Live2D",
  "Layers",
);
const layersDirectory = path.resolve(
  projectDirectory,
  process.argv[2] ?? defaultLayersDirectory,
);
const psdPath = path.join(layersDirectory, "AyachiNene-Live2D.psd");
const layout = JSON.parse(
  fs.readFileSync(path.join(layersDirectory, "layout.json"), "utf8"),
);

initializeCanvas(
  () => {
    throw new Error("Canvas output was not requested");
  },
  (width, height) => ({
    width,
    height,
    data: new Uint8ClampedArray(width * height * 4),
  }),
);

const psd = readPsd(fs.readFileSync(psdPath), {
  useImageData: true,
  skipThumbnail: true,
});
const visiblePixels = psd.children.map((layer) => {
  const alpha = layer.imageData?.data?.filter(
    (_, index) => index % 4 === 3,
  );
  return {
    name: layer.name,
    hidden: Boolean(layer.hidden),
    width: layer.imageData?.width ?? 0,
    height: layer.imageData?.height ?? 0,
    opaquePixels: alpha
      ? alpha.reduce((count, value) => count + (value > 0 ? 1 : 0), 0)
      : 0,
  };
});

if (visiblePixels.length !== layout.layers.length) {
  throw new Error(
    `Expected ${layout.layers.length} layers, received ${visiblePixels.length}`,
  );
}
if (visiblePixels.some((layer) => layer.opaquePixels === 0)) {
  throw new Error("At least one PSD layer has no visible pixels");
}
console.log(
  JSON.stringify(
    {
      width: psd.width,
      height: psd.height,
      layers: visiblePixels,
    },
    null,
    2,
  ),
);
