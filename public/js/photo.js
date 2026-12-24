// Turns whatever the phone hands us into an upright JPEG under the 4 MB limit.
const LIMIT = 3.6 * 1024 * 1024;

async function decode(file) {
  if (window.createImageBitmap) {
    try { return await createImageBitmap(file, { imageOrientation: "from-image" }); } catch { /* try <img> */ }
  }
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    return img;
  } finally { URL.revokeObjectURL(url); }
}

export async function preparePhoto(file, quarterTurns = 0) {
  if (!file || (file.type && !file.type.startsWith("image/"))) {
    throw new Error("That file isn't a photo. Choose a JPEG, PNG or WebP picture.");
  }
  let src;
  try { src = await decode(file); } catch {
    throw new Error("Your browser can't open this kind of photo. Take a screenshot of it and choose the screenshot.");
  }
  const w = src.width, ht = src.height, turned = quarterTurns % 2 !== 0;
  let side = 2200, quality = 0.88, blob = null;
  for (let i = 0; i < 7; i++) {
    const k = Math.min(1, side / Math.max(w, ht));
    const cw = Math.max(1, Math.round(w * k)), ch = Math.max(1, Math.round(ht * k));
    const canvas = document.createElement("canvas");
    canvas.width = turned ? ch : cw;
    canvas.height = turned ? cw : ch;
    const c = canvas.getContext("2d");
    c.fillStyle = "#fff";
    c.fillRect(0, 0, canvas.width, canvas.height);
    c.translate(canvas.width / 2, canvas.height / 2);
    c.rotate((quarterTurns * Math.PI) / 2);
    c.drawImage(src, -cw / 2, -ch / 2, cw, ch);
    blob = await new Promise((r) => canvas.toBlob(r, "image/jpeg", quality));
    if (blob && blob.size <= LIMIT) break;
    side = Math.round(side * 0.8);
    quality = Math.max(0.6, quality - 0.07);
  }
  if (src.close) src.close();
  if (!blob || blob.size > LIMIT) throw new Error("This photo is too big to send. Crop it to the question and try again.");
  return { blob, before: file.size, after: blob.size };
}

export function size(bytes) {
  return bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}
