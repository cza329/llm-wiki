/**
 * Project management routes.
 */
import { Router } from "express"
import * as nodePath from "node:path"
import { createProject, openProject, listDirectory, fileExists } from "@/commands/fs"

const router = Router()

router.get("/api/v1/projects", async (_req, res) => {
  res.json({ projects: [] })
})

router.post("/api/v1/projects", async (req, res) => {
  try {
    const { name, path } = req.body
    const project = await createProject(name ?? nodePath.basename(path), path)
    res.json(project)
  } catch (e: any) {
    res.status(500).json({ error: e.message })
  }
})

router.get("/api/v1/projects/:id", async (req, res) => {
  const projectPath = req.query.path as string
  if (!projectPath) {
    res.status(400).json({ error: "path query parameter required" })
    return
  }
  try {
    const project = await openProject(projectPath)
    res.json(project)
  } catch (e: any) {
    res.status(500).json({ error: e.message })
  }
})

export default router
