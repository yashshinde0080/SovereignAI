import type { ImageAttachment } from '@/types';

const DATABASE = 'sovereignai-chat-attachments';
const STORE = 'images';
const pendingImages = new Map<string, number>();

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error('Could not open image storage'));
  });
}

async function storeBlob(id: string, blob: Blob): Promise<void> {
  const db = await openDatabase();
  await new Promise<void>((resolve, reject) => {
    const transaction = db.transaction(STORE, 'readwrite');
    transaction.objectStore(STORE).put(blob, id);
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error ?? new Error('Could not save image'));
    transaction.onabort = () => reject(transaction.error ?? new Error('Image save was cancelled'));
  });
  db.close();
}

async function loadBlob(id: string): Promise<Blob> {
  const db = await openDatabase();
  const blob = await new Promise<Blob | undefined>((resolve, reject) => {
    const request = db.transaction(STORE, 'readonly').objectStore(STORE).get(id);
    request.onsuccess = () => resolve(request.result as Blob | undefined);
    request.onerror = () => reject(request.error ?? new Error('Could not load attached image'));
  });
  db.close();
  if (!blob) throw new Error('Attached image is no longer available in this browser');
  return blob;
}

export async function removeStoredImage(id: string): Promise<void> {
  pendingImages.delete(id);
  const db = await openDatabase();
  await new Promise<void>((resolve, reject) => {
    const transaction = db.transaction(STORE, 'readwrite');
    transaction.objectStore(STORE).delete(id);
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error ?? new Error('Could not remove image'));
  });
  db.close();
}

export function markImageAttached(id: string): void {
  pendingImages.delete(id);
}

export async function pruneStoredImages(retainedIds: Set<string>): Promise<void> {
  const db = await openDatabase();
  await new Promise<void>((resolve, reject) => {
    const transaction = db.transaction(STORE, 'readwrite');
    const store = transaction.objectStore(STORE);
    const request = store.getAllKeys();
    request.onsuccess = () => {
      const now = Date.now();
      for (const id of request.result as string[]) {
        const pendingAt = pendingImages.get(id);
        if (retainedIds.has(id) || (pendingAt !== undefined && now - pendingAt < 60 * 60 * 1000)) continue;
        store.delete(id);
        pendingImages.delete(id);
      }
    };
    request.onerror = () => reject(request.error ?? new Error('Could not inspect stored images'));
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error ?? new Error('Could not prune stored images'));
  });
  db.close();
}

export async function saveImageAttachment(file: File): Promise<ImageAttachment> {
  if (file.size === 0 || file.size > 10 * 1024 * 1024) {
    throw new Error('Images must be between 1 byte and 10MB');
  }
  const id = crypto.randomUUID();
  const mimeType = file.type || ({
    png: 'image/png',
    jpg: 'image/jpeg',
    jpeg: 'image/jpeg',
    webp: 'image/webp',
    gif: 'image/gif',
  }[file.name.split('.').pop()?.toLowerCase() ?? ''] ?? '');
  if (!['image/png', 'image/jpeg', 'image/webp', 'image/gif'].includes(mimeType)) {
    throw new Error('Unsupported image MIME type');
  }
  const original = new Blob([file], { type: mimeType });
  const bitmap = await createImageBitmap(file);
  if (bitmap.width > 10_000 || bitmap.height > 10_000 || bitmap.width * bitmap.height > 40_000_000) {
    bitmap.close();
    throw new Error('Image dimensions exceed the 10000px / 40 megapixel limit');
  }
  const scale = Math.min(1, 320 / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(bitmap.width * scale));
  canvas.height = Math.max(1, Math.round(bitmap.height * scale));
  const context = canvas.getContext('2d');
  if (!context) {
    bitmap.close();
    throw new Error('Could not create an image preview');
  }
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  const preview = canvas.toDataURL('image/jpeg', 0.82);
  await storeBlob(id, original);
  pendingImages.set(id, Date.now());
  return {
    id,
    url: preview,
    filename: file.name,
    mimeType,
    size: file.size,
  };
}

export async function imageDataUrl(id: string): Promise<string> {
  const blob = await loadBlob(id);
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error ?? new Error('Could not read attached image'));
    reader.readAsDataURL(blob);
  });
}
