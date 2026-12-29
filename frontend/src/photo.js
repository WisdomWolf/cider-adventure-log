// Shrink a picked image in the browser before upload (phone photos can be
// several MB). Re-drawing also drops the photo's EXIF data, location included.
export async function shrinkPhoto(file, maxSide) {
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    const context = canvas.getContext("2d");
    // JPEG has no transparency; without this, clear areas turn black.
    context.fillStyle = "#fff";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close?.();
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
    return blob || file;
  } catch (e) {
    return file; // Let the server decode it (or say it can't).
  }
}

// Longest side for a beverage's photo; shown a few hundred pixels wide.
export const BEVERAGE_PHOTO_SIDE = 1200;
