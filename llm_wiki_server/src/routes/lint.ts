/**
 * Lint routes: structural + semantic wiki quality checks.
 * Reuses original llm_wiki/src/lib/lint.ts directly.
 */
import { Router } from "express"
import { runStructuralLint, runSemanticLint } from "@/lib/lint"
import { loadServerConfig } from "../config.js"

const router = Router()

/**
 * POST /api/v1/projects/:id/lint/structural
 * Quick structural check (no LLM): orphans, broken links, no-outlinks.
 */
router.post("/api/v1/projects/:id/lint/structural", async (req, res) => {
  const { projectPath } = req.body
  if (!projectPath) {
    res.status(400).json({ error: "projectPath required" })
    return
  }

  try {
    console.log(`[lint] Structural lint: ${projectPath}`)
    const results = await runStructuralLint(projectPath)
    console.log(`[lint] Structural done: ${results.length} issues`)
    res.json({ results })
  } catch (e: any) {
    console.error(`[lint] Structural failed: ${e.message}`)
    res.status(500).json({ error: e.message })
  }
})

/**
 * POST /api/v1/projects/:id/lint/semantic
 * LLM-driven semantic check: contradictions, stale info, missing pages, suggestions.
 */
router.post("/api/v1/projects/:id/lint/semantic", async (req, res) => {
  const { projectPath } = req.body
  if (!projectPath) {
    res.status(400).json({ error: "projectPath required" })
    return
  }

  try {
    const config = loadServerConfig()
    console.log(`[lint] Semantic lint: ${projectPath}`)
    const results = await runSemanticLint(projectPath, config.llmConfig)
    console.log(`[lint] Semantic done: ${results.length} issues`)
    res.json({ results })
  } catch (e: any) {
    console.error(`[lint] Semantic failed: ${e.message}`)
    res.status(500).json({ error: e.message })
  }
})

export default router
