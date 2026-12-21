import type { EvidenceImage } from '../types';

/**
 * Compress an uploaded image File on-device via Canvas so embedded images stay crisp
 * in Word A4 tables while keeping .eewh.json project files fast and lightweight (~80–150 KB).
 */
export async function compressImageFile(file: File, maxWidth = 1200, quality = 0.82): Promise<EvidenceImage> {
  const rawUrl = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ''));
    reader.onerror = () => reject(new Error('讀取圖片失敗'));
    reader.readAsDataURL(file);
  });

  const dataUrl = await new Promise<string>((resolve) => {
    const img = new Image();
    img.onload = () => {
      const scale = img.width > maxWidth ? maxWidth / img.width : 1;
      const w = Math.max(1, Math.round(img.width * scale));
      const h = Math.max(1, Math.round(img.height * scale));
      const canvas = document.createElement('canvas');
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext('2d');
      if (!ctx) return resolve(rawUrl);
      ctx.fillStyle = '#ffffff';
      ctx.fillRect(0, 0, w, h);
      ctx.drawImage(img, 0, 0, w, h);
      resolve(canvas.toDataURL('image/jpeg', quality));
    };
    img.onerror = () => resolve(rawUrl);
    img.src = rawUrl;
  });

  const cleanName = file.name.replace(/\.[^.]+$/, '');
  return {
    id: `img_${Math.random().toString(36).slice(2, 10)}`,
    name: file.name,
    caption: cleanName,
    dataUrl,
  };
}
