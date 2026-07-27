/**
 * File operation routes: list, read content.
 */
import { Router } from "express"
import * as nodePath from "node:path"
import { listDirectory, readFile, fileExists } from "@/commands/fs"

const router = Router()

router.get("/api/v1/projects/:id/files", async (req, res) => {
  const projectPath = req.query.path as string
  const dir = req.query.dir as string
  if (!projectPath) {
    res.status(400).json({ error: "path query parameter required" })
    return
  }
  try {
    const target = dir ?? projectPath
    const nodes = await listDirectory(target)
    res.json({ files: nodes })
  } catch (e: any) {
    res.status(500).json({ error: e.message })
  }
})

router.get("/api/v1/projects/:id/files/content", async (req, res) => {
  const filePath = req.query.path as string
  if (!filePath) {
    res.status(400).json({ error: "path query parameter required" })
    return
  }
  try {
    const exists = await fileExists(filePath)
    if (!exists) {
      res.status(404).json({ error: "File not found" })
      return
    }
    const content = await readFile(filePath)
    res.json({ path: filePath, content })
  } catch (e: any) {
    res.status(500).json({ error: e.message })
  }
})

export default router
