import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { initializeCanvas, readPsd, writePsdBuffer } from "ag-psd";
import { PNG } from "pngjs";

const toolDirectory = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(process.argv[2] ?? path.join(toolDirectory, "..", "..", "artifacts", "live2d", "AyachiNeneDeskPet_v001"));
const metadataPath = path.join(root, "07_metadata", "manifest.json");
const manifest = JSON.parse(fs.readFileSync(metadataPath, "utf8"));
const layers = [...manifest.layers].sort((a, b) => a.z_order - b.z_order);
const canvasWidth = manifest.canvas_width ?? 1024;
const canvasHeight = manifest.canvas_height ?? 1536;
const psdPath = path.join(root, "AyachiNene_Live2D_Source.psd");

function readPng(filePath) {
  const png = PNG.sync.read(fs.readFileSync(filePath));
  return {
    width: png.width,
    height: png.height,
    data: new Uint8Array(png.data),
  };
}

function groupNode(name, id) {
  return {
    name,
    id,
    opacity: 1,
    hidden: false,
    blendMode: "normal",
    children: [],
    __path: name,
  };
}

const rootNode = groupNode("Root", 9000);
const nodes = new Map([["Root", rootNode]]);
let nextGroupId = 9001;

function ensureGroup(parentPath, name) {
  const fullPath = `${parentPath}/${name}`;
  if (!nodes.has(fullPath)) {
    const parent = nodes.get(parentPath);
    if (!parent) throw new Error(`Missing PSD parent group ${parentPath}`);
    const created = groupNode(name, nextGroupId++);
    created.__path = fullPath;
    parent.children.push(created);
    nodes.set(fullPath, created);
  }
  return nodes.get(fullPath);
}

for (const entry of layers) {
  const parts = String(entry.parent).split("/").filter(Boolean);
  if (parts[0] !== "Root") throw new Error(`Unexpected parent path ${entry.parent}`);
  let parentPath = "Root";
  for (const part of parts.slice(1)) {
    ensureGroup(parentPath, part);
    parentPath = `${parentPath}/${part}`;
  }
  const parent = nodes.get(parentPath);
  const trimmedPath = path.join(root, entry.trimmed_png_path);
  const imageData = readPng(trimmedPath);
  if (imageData.width !== entry.trim_width || imageData.height !== entry.trim_height) {
    throw new Error(`${entry.layer_id}: trimmed PNG size does not match manifest`);
  }
  parent.children.push({
    name: entry.layer_id,
    id: Number(entry.z_order),
    left: Number(entry.trim_offset_x),
    top: Number(entry.trim_offset_y),
    opacity: 1,
    hidden: !Boolean(entry.default_visible),
    blendMode: "normal",
    imageData,
    __z: Number(entry.z_order),
    __layerId: entry.layer_id,
  });
}

function groupSortKey(node) {
  const values = [];
  for (const child of node.children) {
    if (child.children) values.push(groupSortKey(child));
    else values.push(child.__z);
  }
  return values.length ? Math.min(...values) : Number.MAX_SAFE_INTEGER;
}

function sortTree(node) {
  node.children.sort((a, b) => {
    const az = a.children ? groupSortKey(a) : a.__z;
    const bz = b.children ? groupSortKey(b) : b.__z;
    return az - bz;
  });
  for (const child of node.children) {
    if (child.children) sortTree(child);
  }
}

sortTree(rootNode);

function stripInternal(node) {
  const clean = { ...node };
  delete clean.__path;
  delete clean.__z;
  delete clean.__layerId;
  if (clean.children) clean.children = clean.children.map(stripInternal);
  return clean;
}

const reconstructedPath = path.join(root, "06_previews", "reconstructed.png");
const psd = {
  width: canvasWidth,
  height: canvasHeight,
  channels: 3,
  bitsPerChannel: 8,
  colorMode: 3,
  imageData: readPng(reconstructedPath),
  imageResources: {
    versionInfo: {
      hasRealMergedData: true,
      writerName: "AyachiNeneDeskPet formal Live2D asset builder",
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
    // ag-psd exposes RGB/8-bit here; the source pipeline is sRGB.  The
    // package records this fact in metadata because this version of ag-psd
    // does not emit an ICC profile payload through its public API.
    iccUntaggedProfile: false,
  },
  children: rootNode.children.map(stripInternal),
};

const buffer = writePsdBuffer(psd, {
  compress: true,
  generateThumbnail: false,
});
fs.writeFileSync(psdPath, buffer);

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

const reopened = readPsd(fs.readFileSync(psdPath), {
  useImageData: true,
  skipThumbnail: true,
});

function collectLeaves(node, output = []) {
  for (const child of node.children ?? []) {
    if (child.children) collectLeaves(child, output);
    else output.push(child);
  }
  return output;
}

const reopenedLeaves = collectLeaves(reopened);
const expectedNames = layers.map((entry) => entry.layer_id);
const actualNames = reopenedLeaves.map((entry) => entry.name);
const expectedSet = new Set(expectedNames);
const actualSet = new Set(actualNames);
const missing = expectedNames.filter((name) => !actualSet.has(name));
const unexpected = actualNames.filter((name) => !expectedSet.has(name));
const duplicateNames = actualNames.filter((name, index) => actualNames.indexOf(name) !== index);
const alphaEmpty = reopenedLeaves
  .filter((layer) => !layer.imageData?.data || !Array.from(layer.imageData.data).some((value, index) => index % 4 === 3 && value > 0))
  .map((layer) => layer.name);
const hiddenMismatches = layers.filter((entry) => {
  const layer = reopenedLeaves.find((candidate) => candidate.name === entry.layer_id);
  return layer && Boolean(layer.hidden) !== !Boolean(entry.default_visible);
}).map((entry) => entry.layer_id);

const validation = {
  status: reopened.width === canvasWidth && reopened.height === canvasHeight &&
    reopenedLeaves.length === layers.length && missing.length === 0 && unexpected.length === 0 &&
    duplicateNames.length === 0 && alphaEmpty.length === 0 && hiddenMismatches.length === 0 ? "passed" : "failed",
  path: path.relative(root, psdPath).replaceAll("\\", "/"),
  bytes: buffer.length,
  canvas: { width: reopened.width, height: reopened.height },
  color_mode: reopened.colorMode,
  bits_per_channel: reopened.bitsPerChannel,
  root_group_count: reopened.children?.length ?? 0,
  layer_count: reopenedLeaves.length,
  expected_layer_count: layers.length,
  missing,
  unexpected,
  duplicate_names: [...new Set(duplicateNames)],
  alpha_empty: alphaEmpty,
  hidden_mismatches: hiddenMismatches,
  profile_note: "RGB 8-bit; source/reference pipeline is sRGB. ag-psd public writer path does not embed an ICC payload in this build.",
};
fs.writeFileSync(path.join(root, "07_metadata", "psd_validation.json"), `${JSON.stringify(validation, null, 2)}\n`);
if (validation.status !== "passed") {
  throw new Error(`PSD validation failed: ${JSON.stringify(validation)}`);
}
console.log(JSON.stringify(validation));
