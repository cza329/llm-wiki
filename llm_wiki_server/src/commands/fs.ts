/**
 * Node.js filesystem adapter replacing Tauri invoke() calls.
 * Implements the same API as llm_wiki/src/commands/fs.ts
 * using Node.js fs/promises.
 */
import { promises as fsp } from "node:fs"
import * as nodePath from "node:path"
import * as crypto from "node:crypto"
import type { FileNode, WikiProject } from "@/types/wiki"

// ── Helpers ─────────────────────────────────────────────────

function toAbsolute(p: string): string {
  return nodePath.resolve(p)
}

function guessMimeType(path: string): string {
  const ext = nodePath.extname(path).toLowerCase()
  const map: Record<string, string> = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".bmp": "image/bmp", ".webp": "image/webp",
    ".svg": "image/svg+xml", ".pdf": "application/pdf",
    ".md": "text/markdown", ".txt": "text/plain",
  }
  return map[ext] ?? "application/octet-stream"
}

async function ensureDir(filePath: string): Promise<void> {
  await fsp.mkdir(nodePath.dirname(filePath), { recursive: true })
}

async function ensureProjectId(projectPath: string): Promise<string> {
  const idPath = nodePath.join(projectPath, ".llm-wiki", "project.json")
  try {
    const raw = await fsp.readFile(idPath, "utf-8")
    const parsed = JSON.parse(raw)
    if (parsed?.id && typeof parsed.id === "string") return parsed.id
  } catch { /* fall through */ }
  const id = crypto.randomUUID()
  await fsp.mkdir(nodePath.dirname(idPath), { recursive: true })
  await fsp.writeFile(idPath, JSON.stringify({ id, createdAt: Date.now() }, null, 2))
  return id
}

// ── File Operations ─────────────────────────────────────────

export async function readFile(
  path: string,
  _options?: { extractImages?: boolean },
): Promise<string> {
  return fsp.readFile(toAbsolute(path), "utf-8")
}

export async function writeFile(path: string, contents: string): Promise<void> {
  const abs = toAbsolute(path)
  await ensureDir(abs)
  await fsp.writeFile(abs, contents, "utf-8")
}

export async function writeFileBase64(path: string, base64: string): Promise<void> {
  const abs = toAbsolute(path)
  await ensureDir(abs)
  await fsp.writeFile(abs, Buffer.from(base64, "base64"))
}

export async function writeFileAtomic(path: string, contents: string): Promise<void> {
  const abs = toAbsolute(path)
  await ensureDir(abs)
  const tmp = abs + ".tmp"
  await fsp.writeFile(tmp, contents, "utf-8")
  await fsp.rename(tmp, abs)
}

export async function listDirectory(path: string): Promise<FileNode[]> {
  const abs = toAbsolute(path)
  let entries
  try {
    entries = await fsp.readdir(abs, { withFileTypes: true })
  } catch {
    return []
  }
  const nodes: FileNode[] = []
  for (const entry of entries) {
    if (entry.name.startsWith(".")) continue
    const fullPath = nodePath.join(abs, entry.name)
    const isDir = entry.isDirectory()
    const node: FileNode = {
      name: entry.name,
      path: nodePath.normalize(fullPath).replace(/\\/g, "/"),
      is_dir: isDir,
    }
    if (isDir) {
      node.children = await listDirectory(fullPath)
    }
    nodes.push(node)
  }
  return nodes
}

export async function copyFile(source: string, destination: string): Promise<void> {
  const absDest = toAbsolute(destination)
  await ensureDir(absDest)
  await fsp.copyFile(toAbsolute(source), absDest)
}

export async function copyDirectory(source: string, destination: string): Promise<string[]> {
  const src = toAbsolute(source)
  const dst = toAbsolute(destination)
  const written: string[] = []
  async function recurse(from: string, to: string) {
    await fsp.mkdir(to, { recursive: true })
    for (const entry of await fsp.readdir(from, { withFileTypes: true })) {
      const fromPath = nodePath.join(from, entry.name)
      const toPath = nodePath.join(to, entry.name)
      if (entry.isDirectory()) {
        await recurse(fromPath, toPath)
      } else {
        await fsp.copyFile(fromPath, toPath)
        written.push(nodePath.normalize(toPath).replace(/\\/g, "/"))
      }
    }
  }
  await recurse(src, dst)
  return written
}

export async function preprocessFile(path: string): Promise<string> {
  const abs = toAbsolute(path)
  const ext = nodePath.extname(abs).toLowerCase()

  if (ext === ".pdf") {
    try {
      const pdfParse = (await import("pdf-parse")).default
      const buf = await fsp.readFile(abs)
      const data = await pdfParse(buf)
      return data.text
    } catch {
      return `[Binary file: ${nodePath.basename(abs)}]`
    }
  }

  // Text-based files
  const textExts = [".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".csv", ".tsv"]
  if (textExts.includes(ext) || !ext) {
    return fsp.readFile(abs, "utf-8")
  }

  return `[Binary file: ${nodePath.basename(abs)}]`
}

export async function deleteFile(path: string): Promise<void> {
  try {
    await fsp.unlink(toAbsolute(path))
  } catch {
    // ignore missing file
  }
}

export async function findRelatedWikiPages(
  projectPath: string,
  sourceName: string,
): Promise<string[]> {
  const wikiDir = nodePath.join(toAbsolute(projectPath), "wiki")
  const results: string[] = []
  const baseName = nodePath.basename(sourceName, nodePath.extname(sourceName)).toLowerCase()

  async function recurse(dir: string) {
    let entries
    try { entries = await fsp.readdir(dir, { withFileTypes: true }) } catch { return }
    for (const entry of entries) {
      const full = nodePath.join(dir, entry.name)
      if (entry.isDirectory()) {
        await recurse(full)
      } else if (entry.name.endsWith(".md")) {
        try {
          const content = await fsp.readFile(full, "utf-8")
          if (content.toLowerCase().includes(baseName)) {
            results.push(nodePath.normalize(full).replace(/\\/g, "/"))
          }
        } catch { /* skip */ }
      }
    }
  }

  await recurse(wikiDir)
  return results
}

export async function createDirectory(path: string): Promise<void> {
  await fsp.mkdir(toAbsolute(path), { recursive: true })
}

export async function fileExists(path: string): Promise<boolean> {
  try {
    await fsp.access(toAbsolute(path))
    return true
  } catch {
    return false
  }
}

export async function getFileModifiedTime(path: string): Promise<number> {
  const stat = await fsp.stat(toAbsolute(path))
  return stat.mtimeMs
}

export async function getFileSize(path: string): Promise<number> {
  const stat = await fsp.stat(toAbsolute(path))
  return stat.size
}

export async function getFileMd5(path: string): Promise<string> {
  const content = await fsp.readFile(toAbsolute(path))
  return crypto.createHash("md5").update(content).digest("hex")
}

export interface FileBase64 {
  base64: string
  mimeType: string
}

export async function readFileAsBase64(path: string): Promise<FileBase64> {
  const buf = await fsp.readFile(toAbsolute(path))
  return {
    base64: buf.toString("base64"),
    mimeType: guessMimeType(path),
  }
}

export async function createProject(name: string, path: string): Promise<WikiProject> {
  const abs = toAbsolute(path)
  await fsp.mkdir(abs, { recursive: true })
  const id = await ensureProjectId(abs)
  return { id, name, path: abs.replace(/\\/g, "/") }
}

export async function openProject(path: string): Promise<WikiProject> {
  const abs = toAbsolute(path)
  const id = await ensureProjectId(abs)
  return { id, name: nodePath.basename(abs), path: abs.replace(/\\/g, "/") }
}

export async function openProjectFolder(_path: string): Promise<void> {
  // no-op in server context
}

export async function clipServerStatus(): Promise<string> { return "unavailable" }
export async function apiServerStatus(): Promise<string> { return "running" }
export async function apiServerReloadConfig(): Promise<string> { return "ok" }
export async function mcpServerEntryPath(): Promise<string> { return "" }
