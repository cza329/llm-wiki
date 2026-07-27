import path from 'node:path';
import os from 'node:os';
import fs from 'node:fs';
import type { MessageItem, ImageItem } from './types.js';
import { MessageItemType } from './types.js';
import { downloadAndDecrypt } from './cdn.js';
import { logger } from '../logger.js';

function detectMimeType(data: Buffer): string {
  if (data[0] === 0x89 && data[1] === 0x50) return 'image/png';
  if (data[0] === 0xFF && data[1] === 0xD8) return 'image/jpeg';
  if (data[0] === 0x47 && data[1] === 0x49) return 'image/gif';
  if (data[0] === 0x52 && data[1] === 0x49) return 'image/webp';
  if (data[0] === 0x42 && data[1] === 0x4D) return 'image/bmp';
  return 'image/jpeg';
}

function getImageCdnData(imageItem: ImageItem): { aesKey: string; encryptQueryParam: string } | null {
  if (imageItem.cdn_media?.aes_key && imageItem.cdn_media?.encrypt_query_param) {
    return {
      aesKey: imageItem.cdn_media.aes_key,
      encryptQueryParam: imageItem.cdn_media.encrypt_query_param,
    };
  }

  if (imageItem.media?.encrypt_query_param && (imageItem.media.aes_key || imageItem.aeskey)) {
    return {
      aesKey: imageItem.media.aes_key ?? imageItem.aeskey!,
      encryptQueryParam: imageItem.media.encrypt_query_param,
    };
  }

  logger.warn('Image item has no usable CDN data', {
    hasCdnMedia: !!imageItem.cdn_media,
    hasAeskey: !!imageItem.aeskey,
    hasMedia: !!imageItem.media,
  });
  return null;
}

function mimeToExt(mimeType: string): string {
  switch (mimeType) {
    case 'image/png': return 'png';
    case 'image/jpeg': return 'jpg';
    case 'image/gif': return 'gif';
    case 'image/webp': return 'webp';
    case 'image/bmp': return 'bmp';
    default: return 'jpg';
  }
}

export async function downloadImage(item: MessageItem): Promise<string | null> {
  const imageItem = item.image_item;
  if (!imageItem) {
    return null;
  }

  const cdnData = getImageCdnData(imageItem);
  if (!cdnData) {
    return null;
  }

  try {
    const decrypted = await downloadAndDecrypt(cdnData.encryptQueryParam, cdnData.aesKey);
    const mimeType = detectMimeType(decrypted);
    const ext = mimeToExt(mimeType);
    const tmpDir = path.join(os.tmpdir(), 'wechat-connect');
    fs.mkdirSync(tmpDir, { recursive: true });
    const fileName = `image-${Date.now()}.${ext}`;
    const filePath = path.join(tmpDir, fileName);
    fs.writeFileSync(filePath, decrypted);
    logger.info('Image downloaded and saved', { path: filePath, size: decrypted.length, mimeType });
    return filePath;
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    logger.warn('Failed to download image', { error: msg });
    return null;
  }
}

export function extractText(item: MessageItem): string {
  if (item.text_item?.text) return item.text_item.text;
  if (item.voice_item?.text) return item.voice_item.text;
  if (item.file_item?.file_name) return `[用户发送了文件: ${item.file_item.file_name}]`;
  if (item.type === MessageItemType.VIDEO) return '[用户发送了视频]';
  return '';
}

export function extractFirstImageUrl(items?: MessageItem[]): MessageItem | undefined {
  return items?.find((item) => item.type === MessageItemType.IMAGE);
}

export function extractFirstFileItem(items?: MessageItem[]): MessageItem | undefined {
  return items?.find((item) => item.type === MessageItemType.FILE);
}

export async function downloadFile(item: MessageItem): Promise<string | null> {
  const fileItem = item.file_item;
  if (!fileItem) return null;

  let aesKey: string | undefined;
  let encryptQueryParam: string | undefined;

  if (fileItem.media?.encrypt_query_param) {
    encryptQueryParam = fileItem.media.encrypt_query_param;
    aesKey = fileItem.media.aes_key;
  } else if (fileItem.cdn_media?.encrypt_query_param) {
    encryptQueryParam = fileItem.cdn_media.encrypt_query_param;
    aesKey = fileItem.cdn_media.aes_key;
  }

  if (!encryptQueryParam || !aesKey) {
    logger.warn('File item has no usable CDN data');
    return null;
  }

  try {
    const decrypted = await downloadAndDecrypt(encryptQueryParam, aesKey);
    const tmpDir = path.join(os.tmpdir(), 'wechat-connect');
    fs.mkdirSync(tmpDir, { recursive: true });
    const fileName = fileItem.file_name || `file-${Date.now()}.bin`;
    const filePath = path.join(tmpDir, fileName);
    fs.writeFileSync(filePath, decrypted);
    logger.info('File downloaded and saved', { path: filePath, size: decrypted.length, name: fileName });
    return filePath;
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    logger.warn('Failed to download file', { error: msg });
    return null;
  }
}
