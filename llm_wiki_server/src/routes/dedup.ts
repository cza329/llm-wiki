/**
 * Dedup routes: detect and merge duplicate wiki entities.
 * Reuses original llm_wiki/src/lib/dedup-runner.ts + dedup-storage.ts.
 */
import { Router } from "express"
import {
  runDuplicateDetection,
  executeMerge,
} from "@/lib/dedup-runner"
import { addNotDuplicate } from "@/lib/dedup-storage"
import { loadServerConfig } from "../config.js"

const router = Router()

/**
 * POST /api/v1/projects/:id/dedup/detect
 * Detect groups of potentially duplicate wiki pages.
 */
router.post("/api/v1/projects/:id/dedup/detect", async (req, res) => {
  const { projectPath } = req.body
  if (!projectPath) {
    res.status(400).json({ error: "projectPath required" })
    return
  }

  try {
    const config = loadServerConfig()
    console.log(`[dedup] Detection: ${projectPath}`)
    const groups = await runDuplicateDetection(projectPath, config.llmConfig)
    console.log(`[dedup] Detection done: ${groups.length} groups`)
    res.json({ groups })
  } catch (e: any) {
    console.error(`[dedup] Detection failed: ${e.message}`)
    res.status(500).json({ error: e.message })
  }
})

/**
 * POST /api/v1/projects/:id/dedup/merge
 * Merge a duplicate group into a canonical page.
 */
router.post("/api/v1/projects/:id/dedup/merge", async (req, res) => {
  const { projectPath, group, canonicalSlug } = req.body
  if (!projectPath || !group || !canonicalSlug) {
    res.status(400).json({ error: "projectPath, group, and canonicalSlug required" })
    return
  }

  try {
    const config = loadServerConfig()
    console.log(`[dedup] Merge: ${canonicalSlug}`)
    const result = await executeMerge(projectPath, group, canonicalSlug, config.llmConfig)
    console.log(`[dedup] Merge done: removed ${result.removedPaths?.length ?? 0} pages`)
    res.json({ result })
  } catch (e: any) {
    console.error(`[dedup] Merge failed: ${e.message}`)
    res.status(500).json({ error: e.message })
  }
})

/**
 * POST /api/v1/projects/:id/dedup/not-duplicate
 * Mark a group as confirmed not-duplicate (persists to whitelist).
 */
router.post("/api/v1/projects/:id/dedup/not-duplicate", async (req, res) => {
  const { projectPath, slugs } = req.body
  if (!projectPath || !Array.isArray(slugs)) {
    res.status(400).json({ error: "projectPath and slugs[] required" })
    return
  }

  try {
    await addNotDuplicate(projectPath, slugs)
    res.json({ ok: true })
  } catch (e: any) {
    res.status(500).json({ error: e.message })
  }
})

export default router
