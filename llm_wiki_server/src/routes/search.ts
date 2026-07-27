/**
 * Wiki search route: search compiled wiki pages.
 */
import { Router } from "express"
import * as nodePath from "node:path"
import * as fs from "node:fs/promises"
import { fileExists } from "@/commands/fs"

const router = Router()

function extractTitle(content: string): string | null {
  const m = content.match(/^---\s*\n([\s\S]*?)\n---/)
  if (!m) return null
  for (const line of m[1].split("\n")) {
    const trimmed = line.trim()
    if (trimmed.startsWith("title:")) {
      let val = trimmed.slice(6).trim()
      if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
        val = val.slice(1, -1)
      }
      return val
    }
  }
  return null
}

async function searchWikiDir(wikiDir: string, query: string) {
  const queryLower = query.toLowerCase()
  const results: Array<{ path: string; title: string; content: string; score: number }> = []

  async function recurse(dir: string) {
    let entries
    try { entries = await fs.readdir(dir, { withFileTypes: true }) } catch { return }
    for (const entry of entries) {
      const full = nodePath.join(dir, entry.name)
      if (entry.isDirectory()) {
        await recurse(full)
      } else if (entry.name.endsWith(".md")) {
        let content: string
        try { content = await fs.readFile(full, "utf-8") } catch { continue }
        const relPath = nodePath.relative(wikiDir, full).replace(/\\/g, "/")
        const title = extractTitle(content) ?? nodePath.basename(full, ".md")
        let score = 0
        if (nodePath.basename(full, ".md").toLowerCase().includes(queryLower)) score = 3
        else if (title.toLowerCase().includes(queryLower)) score = 2
        else if (content.toLowerCase().includes(queryLower)) score = 1
        if (score > 0) {
          results.push({ path: relPath, title, content: content.slice(0, 8000), score })
        }
      }
    }
  }

  await recurse(wikiDir)
  results.sort((a, b) => b.score - a.score)
  return results
}

router.post("/api/v1/projects/:id/search", async (req, res) => {
  const { projectPath, query } = req.body
  if (!projectPath || !query) {
    res.status(400).json({ error: "projectPath and query required" })
    return
  }
  try {
    const wikiDir = nodePath.join(projectPath, "wiki")
    const exists = await fileExists(wikiDir)
    if (!exists) {
      res.json({ articles: [], message: "Wiki not compiled yet" })
      return
    }
    const results = await searchWikiDir(wikiDir, query)
    res.json({ articles: results })
  } catch (e: any) {
    res.status(500).json({ error: e.message })
  }
})

export default router
