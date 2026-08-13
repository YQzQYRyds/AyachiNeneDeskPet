import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { writePsdBuffer } from "ag-psd";
import { PNG } from "pngjs";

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
const modelDirectory = path.join(layersDirectory, "Model");
const layoutPath = path.join(layersDirectory, "layout.json");
const previewPath = path.join(layersDirectory, "AyachiNene-preview.png");
const outputPath = path.join(layersDirectory, "AyachiNene-Live2D.psd");

function readPng(filePath) {
  const png = PNG.sync.read(fs.readFileSync(filePath));
  return {
    width: png.width,
    height: png.height,
    data: new Uint8Array(png.data),
  };
}

const layout = JSON.parse(fs.readFileSync(layoutPath, "utf8"));
const childrenBackToFront = layout.layers.map((layer, index) => {
  const fileName = `${layer.name.toLowerCase()}.png`;
  const imageData = readPng(path.join(modelDirectory, fileName));
  return {
    name: layer.name,
    id: index + 1,
    left: Math.round(layer.x),
    top: Math.round(layer.y),
    opacity: 1,
    hidden: !layer.visible,
    blendMode: "normal",
    imageData,
  };
});

const psd = {
  width: layout.canvasWidth,
  height: layout.canvasHeight,
  channels: 3,
  bitsPerChannel: 8,
  colorMode: 3,
  imageData: readPng(previewPath),
  imageResources: {
    versionInfo: {
      hasRealMergedData: true,
      writerName: "AyachiNeneDeskPet Asset Builder",
      readerName: "Adobe Photoshop",
      fileVersion: 1,
    },
    resolutionInfo: {
      horizontalResolution: 72,
      horizontalResolutionUnit: "PPI",
      widthUnit: "Inches",
      verticalResolution: 72,
      verticalResolutionUnit: "PPI",
      heightUnit: "Inches",
    },
  },
  // Cubism's PSD importer preserves this sequence as draw order, with later
  // entries above earlier entries.  Keep the authored back-to-front order.
  children: childrenBackToFront,
};

const buffer = writePsdBuffer(psd, {
  compress: false,
  generateThumbnail: false,
});
fs.writeFileSync(outputPath, buffer);
console.log(`wrote ${outputPath}`);
console.log(`layers ${psd.children.length}, bytes ${buffer.length}`);
