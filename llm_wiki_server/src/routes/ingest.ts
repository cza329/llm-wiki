/**
 * Ingest routes: compile sources into wiki pages using original llm_wiki ingest.ts
 */
import { Router } from "express"
import * as nodePath from "node:path"
import * as nodeFs from "node:fs/promises"
import * as nodeCrypto from "node:crypto"
import { autoIngest } from "@/lib/ingest"
import { checkIngestCache } from "@/lib/ingest-cache"
import { sourceIdentityForPath } from "@/lib/source-identity"
import { createDirectory, fileExists, readFile } from "@/commands/fs"
import { loadServerConfig } from "../config.js"

const router = Router()

/** Extensions that the original llm_wiki will ingest. */
const INGESTABLE_EXTS = new Set([
  "md", "mdx", "txt", "pdf", "doc", "docx", "pptx", "xlsx",
  "odt", "odp", "ods", "xls", "csv", "json", "html", "htm",
  "rtf", "xml", "yaml", "yml",
])

function isIngestable(fileName: string): boolean {
  const dot = fileName.lastIndexOf(".")
  if (dot < 0) return false
  return INGESTABLE_EXTS.has(fileName.slice(dot + 1).toLowerCase())
}

/**
 * Initialize wiki directory structure for a project.
 * Mirrors llm_wiki's ensureWikiStructure but simpler for server use.
 */
async function ensureWikiStructure(projectPath: string) {
  const dirs = [
    nodePath.join(projectPath, "raw", "sources"),
    nodePath.join(projectPath, "wiki", "entities"),
    nodePath.join(projectPath, "wiki", "concepts"),
    nodePath.join(projectPath, "wiki", "sources"),
  ]
  for (const d of dirs) {
    await createDirectory(d)
  }

  // Write purpose.md if missing
  const purposePath = nodePath.join(projectPath, "purpose.md")
  if (!(await fileExists(purposePath))) {
    await nodeFs.writeFile(purposePath, "---\ntitle: Wiki Purpose\n---\n\nA personal knowledge base.\n")
  }

  // Write schema.md if missing
  const schemaPath = nodePath.join(projectPath, "schema.md")
  if (!(await fileExists(schemaPath))) {
    await nodeFs.writeFile(schemaPath, "---\ntitle: Wiki Schema\n---\n\nPage types: entities, concepts, sources.\n")
  }

  // Write wiki/index.md if missing
  const indexPath = nodePath.join(projectPath, "wiki", "index.md")
  if (!(await fileExists(indexPath))) {
    await nodeFs.writeFile(indexPath, "---\ntitle: Wiki Index\n---\n\n# Wiki Index\n\nWelcome to your knowledge base.\n")
  }

  // Write wiki/overview.md if missing
  const overviewPath = nodePath.join(projectPath, "wiki", "overview.md")
  if (!(await fileExists(overviewPath))) {
    await nodeFs.writeFile(overviewPath, "---\ntitle: Wiki Overview\n---\n\n# Wiki Overview\n\nThis knowledge base contains compiled wiki pages.\n")
  }
}

/**
 * POST /api/v1/projects/:id/sources/ingest
 * Ingest a single source file.
 * Returns { wasCached: true } if the file was already compiled and unchanged.
 */
router.post("/api/v1/projects/:id/sources/ingest", async (req, res) => {
  const { projectPath, sourcePath } = req.body
  if (!projectPath || !sourcePath) {
    res.status(400).json({ error: "projectPath and sourcePath required" })
    return
  }

  // Filter non-ingestable extensions
  const fileName = nodePath.basename(sourcePath)
  if (!isIngestable(fileName)) {
    res.json({ filesWritten: [], sourcePath, skipped: true, reason: `non-ingestable extension: ${nodePath.extname(fileName)}` })
    return
  }

  try {
    await ensureWikiStructure(projectPath)
    const config = loadServerConfig()

    // Check cache first — skip LLM calls if file is unchanged
    const sourceIdentity = sourceIdentityForPath(projectPath, sourcePath)
    let sourceContent: string
    try {
      sourceContent = await readFile(sourcePath)
    } catch (e: any) {
      console.log(`[ingest:diag] readFile failed for ${sourcePath}: ${e?.message || e}; sourceContent=""`)
      sourceContent = ""
    }
    console.log(`[ingest:diag] route projectPath=${projectPath} sourcePath=${sourcePath} sourceIdentity=${JSON.stringify(sourceIdentity)} sourceContent.length=${sourceContent.length}`)
    const cached = await checkIngestCache(projectPath, sourceIdentity, sourceContent)
    console.log(`[ingest:diag] checkIngestCache → ${cached ? `HIT (${cached.length} files)` : "MISS"}`)
    if (cached) {
      console.log(`[ingest] Cached (skipped): ${fileName}`)
      res.json({ filesWritten: cached, sourcePath, wasCached: true })
      return
    }

    // Set up abort: if the client disconnects, cancel the ingest
    const ac = new AbortController()
    req.on("close", () => {
      if (!res.writableEnded) {
        console.log(`[ingest] Client disconnected, aborting: ${fileName}`)
        ac.abort()
      }
    })

    console.log(`[ingest] Starting: ${sourcePath}`)
    const filesWritten = await autoIngest(projectPath, sourcePath, config.llmConfig)
    console.log(`[ingest] Done: ${filesWritten.length} pages written`)

    res.json({ filesWritten, sourcePath, wasCached: false })
  } catch (e: any) {
    if (e.name === "AbortError") {
      console.log(`[ingest] Aborted: ${sourcePath}`)
      return
    }
    console.error(`[ingest] Failed: ${e.message}`, e.stack)
    if (!res.headersSent) {
      res.status(500).json({ error: e.message, sourcePath })
    }
  }
})

/**
 * POST /api/v1/projects/:id/sources/ingest-all
 * Ingest all source files in raw/sources/.
 * Skips cached (unchanged) files and non-ingestable extensions.
 */
router.post("/api/v1/projects/:id/sources/ingest-all", async (req, res) => {
  const { projectPath } = req.body
  if (!projectPath) {
    res.status(400).json({ error: "projectPath required" })
    return
  }

  try {
    await ensureWikiStructure(projectPath)
    const config = loadServerConfig()

    const sourcesDir = nodePath.join(projectPath, "raw", "sources")
    let entries
    try {
      entries = await nodeFs.readdir(sourcesDir)
    } catch {
      res.status(400).json({ error: "No sources directory found" })
      return
    }

    // Filter to only ingestable, non-hidden files
    const sourceFiles = entries.filter(f =>
      !f.startsWith(".") && !f.endsWith(".tmp") && isIngestable(f)
    )

    const results: Array<{
      source: string
      filesWritten: string[]
      wasCached?: boolean
      skipped?: boolean
      reason?: string
      error?: string
    }> = []

    for (const fileName of sourceFiles) {
      const sourcePath = nodePath.join(sourcesDir, fileName)

      // Check cache
      const sourceIdentity = sourceIdentityForPath(projectPath, sourcePath)
      let sourceContent: string
      try {
        sourceContent = await readFile(sourcePath)
      } catch {
        sourceContent = ""
      }
      const cached = await checkIngestCache(projectPath, sourceIdentity, sourceContent)
      if (cached) {
        console.log(`[ingest-all] Cached (skipped): ${fileName}`)
        results.push({ source: fileName, filesWritten: cached, wasCached: true })
        continue
      }

      try {
        console.log(`[ingest-all] Processing: ${fileName}`)
        const filesWritten = await autoIngest(projectPath, sourcePath, config.llmConfig)
        results.push({ source: fileName, filesWritten })
      } catch (e: any) {
        console.error(`[ingest-all] Failed: ${fileName}: ${e.message}`)
        results.push({ source: fileName, filesWritten: [], error: e.message })
      }
    }

    // Also report non-ingestable files that were skipped
    const skippedFiles = entries.filter(f =>
      !f.startsWith(".") && !f.endsWith(".tmp") && !isIngestable(f)
    )
    for (const fileName of skippedFiles) {
      results.push({
        source: fileName,
        filesWritten: [],
        skipped: true,
        reason: `non-ingestable: ${nodePath.extname(fileName)}`,
      })
    }

    res.json({ totalSources: sourceFiles.length, results })
  } catch (e: any) {
    console.error(`[ingest-all] Fatal: ${e.message}`, e.stack)
    res.status(500).json({ error: e.message })
  }
})

/**
 * POST /api/v1/projects/:id/sources/cache-check
 * Check which source files are already cached.
 * Body: { projectPath, sourceFiles: string[] }
 * Returns: { results: { [fileName]: { cached: boolean, filesWritten: string[] } } }
 */
router.post("/api/v1/projects/:id/sources/cache-check", async (req, res) => {
  const { projectPath, sourceFiles } = req.body
  if (!projectPath || !Array.isArray(sourceFiles)) {
    res.status(400).json({ error: "projectPath and sourceFiles[] required" })
    return
  }

  try {
    const results: Record<string, { cached: boolean; filesWritten: string[] }> = {}
    for (const fileName of sourceFiles) {
      if (!isIngestable(fileName)) {
        results[fileName] = { cached: false, filesWritten: [], skipped: true, reason: "non-ingestable" }
        continue
      }
      const sourcePath = nodePath.join(projectPath, "raw", "sources", fileName)
      const sourceIdentity = sourceIdentityForPath(projectPath, sourcePath)
      let sourceContent: string
      try {
        sourceContent = await readFile(sourcePath)
      } catch {
        sourceContent = ""
      }
      const cached = await checkIngestCache(projectPath, sourceIdentity, sourceContent)
      if (cached) {
        results[fileName] = { cached: true, filesWritten: cached }
      } else {
        results[fileName] = { cached: false, filesWritten: [] }
      }
    }
    res.json({ results })
  } catch (e: any) {
    res.status(500).json({ error: e.message })
  }
})

export default router
