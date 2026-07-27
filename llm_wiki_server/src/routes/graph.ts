/**
 * Knowledge graph routes: build, search, and analyze wiki graph.
 * Reuses original llm_wiki/src/lib/wiki-graph.ts, graph-search.ts, etc.
 */
import { Router } from "express"
import { buildWikiGraph } from "@/lib/wiki-graph"
import { applyGraphSearch } from "@/lib/graph-search"
import {
  findSurprisingConnections,
  detectKnowledgeGaps,
} from "@/lib/graph-insights"
import { buildRetrievalGraph, getRelatedNodes } from "@/lib/graph-relevance"

const router = Router()

/**
 * GET /api/v1/projects/:id/graph
 * Build and return the full wiki graph with communities.
 */
router.get("/api/v1/projects/:id/graph", async (req, res) => {
  const projectPath = req.query.projectPath as string
  if (!projectPath) {
    res.status(400).json({ error: "projectPath query param required" })
    return
  }

  try {
    const { nodes, edges, communities } = await buildWikiGraph(projectPath)
    res.json({ nodes, edges, communities })
  } catch (e: any) {
    console.error(`[graph] Build failed: ${e.message}`)
    res.status(500).json({ error: e.message })
  }
})

/**
 * POST /api/v1/projects/:id/graph/search
 * Search graph nodes by query.
 */
router.post("/api/v1/projects/:id/graph/search", async (req, res) => {
  const { projectPath, query } = req.body
  if (!projectPath || !query) {
    res.status(400).json({ error: "projectPath and query required" })
    return
  }

  try {
    const { nodes, edges } = await buildWikiGraph(projectPath)
    const result = applyGraphSearch(nodes, edges, query)
    res.json(result)
  } catch (e: any) {
    res.status(500).json({ error: e.message })
  }
})

/**
 * GET /api/v1/projects/:id/graph/insights
 * Get surprising connections and knowledge gaps.
 */
router.get("/api/v1/projects/:id/graph/insights", async (req, res) => {
  const projectPath = req.query.projectPath as string
  if (!projectPath) {
    res.status(400).json({ error: "projectPath query param required" })
    return
  }

  try {
    const { nodes, edges, communities } = await buildWikiGraph(projectPath)
    const surprisingConnections = findSurprisingConnections(nodes, edges, communities)
    const knowledgeGaps = detectKnowledgeGaps(nodes, edges, communities)
    res.json({ surprisingConnections, knowledgeGaps })
  } catch (e: any) {
    res.status(500).json({ error: e.message })
  }
})

/**
 * GET /api/v1/projects/:id/graph/related
 * Get nodes related to a specific node.
 */
router.get("/api/v1/projects/:id/graph/related", async (req, res) => {
  const projectPath = req.query.projectPath as string
  const nodeId = req.query.nodeId as string
  const limit = parseInt(req.query.limit as string) || 5

  if (!projectPath || !nodeId) {
    res.status(400).json({ error: "projectPath and nodeId query params required" })
    return
  }

  try {
    const graph = await buildRetrievalGraph(projectPath)
    const related = getRelatedNodes(nodeId, graph, limit)
    res.json({ related })
  } catch (e: any) {
    res.status(500).json({ error: e.message })
  }
})

export default router
