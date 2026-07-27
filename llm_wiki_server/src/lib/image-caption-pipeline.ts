/**
 * Stub: image-caption-pipeline replaced with passthrough.
 * Captioning is gated by multimodalConfig.enabled (false in server config).
 */

export async function captionMarkdownImages(content: string): Promise<string> {
  return content
}

export function loadCaptionCache(): Record<string, string> {
  return {}
}
