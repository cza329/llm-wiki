/**
 * Enrich routes: post-ingest wikilink enrichment.
 * Reuses original llm_wiki/src/lib/enrich-wikilinks.ts.
 */
import { Router } from "express"
import * as nodePath from "node:path"
import * as nodeFs from "node:fs/promises"
import { enrichWithWikilinks } from "@/lib/enrich-wikilinks"
import { loadServerConfig } from "../config.js"

const router = Router()

/**
 * POST /api/v1/projects/:id/enrich/wikilinks
 * Enrich wikilinks for a single wiki page.
 */
router.post("/api/v1/projects/:id/enrich/wikilinks", async (req, res) => {
  const { projectPath, filePath } = req.body
  if (!projectPath || !filePath) {
    res.status(400).json({ error: "projectPath and filePath required" })
    return
  }

  try {
    const config = loadServerConfig()
    console.log(`[enrich] Enriching: ${filePath}`)
    await enrichWithWikilinks(projectPath, filePath, config.llmConfig)
    res.json({ enriched: true })
  } catch (e: any) {
    console.error(`[enrich] Failed: ${e.message}`)
    res.status(500).json({ error: e.message })
  }
})

/**
 * POST /api/v1/projects/:id/enrich/wikilinks/all
 * Enrich wikilinks for all wiki pages.
 */
router.post("/api/v1/projects/:id/enrich/wikilinks/all", async (req, res) => {
  const { projectPath } = req.body
  if (!projectPath) {
    res.status(400).json({ error: "projectPath required" })
    return
  }

  try {
    const config = loadServerConfig()
    const wikiDir = nodePath.join(projectPath, "wiki")
    let processed = 0
    const errors: string[] = []

    async function walk(dir: string) {
      const entries = await nodeFs.readdir(dir, { withFileTypes: true })
      for (const entry of entries) {
        const full = nodePath.join(dir, entry.name)
        if (entry.isDirectory()) {
          await walk(full)
        } else if (entry.name.endsWith(".md") && !entry.name.startsWith(".")) {
          try {
            await enrichWithWikilinks(projectPath, full, config.llmConfig)
            processed++
          } catch (e: any) {
            errors.push(`${entry.name}: ${e.message}`)
          }
        }
      }
    }

    console.log(`[enrich] Enriching all pages in: ${wikiDir}`)
    await walk(wikiDir)
    console.log(`[enrich] Done: ${processed} enriched, ${errors.length} errors`)
    res.json({ processed, errors })
  } catch (e: any) {
    console.error(`[enrich] Fatal: ${e.message}`)
    res.status(500).json({ error: e.message })
  }
})

export default router
