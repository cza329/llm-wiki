/**
 * LLM Wiki Server - Express API server that reuses original llm_wiki TypeScript code.
 * Replaces the Tauri desktop app's backend with a Node.js HTTP server.
 */
import express from "express"
import cors from "cors"
import { EnvHttpProxyAgent, setGlobalDispatcher } from "undici"

import healthRouter from "./routes/health.js"
import projectsRouter from "./routes/projects.js"
import filesRouter from "./routes/files.js"
import searchRouter from "./routes/search.js"
import ingestRouter from "./routes/ingest.js"
import lintRouter from "./routes/lint.js"
import dedupRouter from "./routes/dedup.js"
import enrichRouter from "./routes/enrich.js"
import graphRouter from "./routes/graph.js"
import sourcesRouter from "./routes/sources.js"

// Node 22 fetch ignores HTTP(S)_PROXY env vars by default; route through undici's
// proxy agent so LLM calls reach dashscope/BigModel via the local proxy.
const _proxyUrl =
  process.env.HTTPS_PROXY || process.env.HTTP_PROXY || process.env.https_proxy || process.env.http_proxy
if (_proxyUrl) {
  try {
    setGlobalDispatcher(new EnvHttpProxyAgent())
    console.log(`[llm-wiki-server] HTTP proxy enabled via undici: ${_proxyUrl}`)
  } catch (e) {
    console.warn(`[llm-wiki-server] Proxy agent init failed:`, (e as Error)?.message || e)
  }
}

const PORT = parseInt(process.env.PORT ?? "19828", 10)

const app = express()
app.use(cors())
app.use(express.json({ limit: "50mb" }))

app.use(healthRouter)
app.use(projectsRouter)
app.use(filesRouter)
app.use(searchRouter)
app.use(ingestRouter)
app.use(lintRouter)
app.use(dedupRouter)
app.use(enrichRouter)
app.use(graphRouter)
app.use(sourcesRouter)

app.listen(PORT, () => {
  console.log(`[llm-wiki-server] Listening on http://0.0.0.0:${PORT}`)
  console.log(`[llm-wiki-server] Endpoints:`)
  console.log(`  GET  /api/v1/health`)
  console.log(`  POST /api/v1/projects`)
  console.log(`  GET  /api/v1/projects/:id/files`)
  console.log(`  GET  /api/v1/projects/:id/files/content`)
  console.log(`  POST /api/v1/projects/:id/search`)
  console.log(`  POST /api/v1/projects/:id/sources/ingest`)
  console.log(`  POST /api/v1/projects/:id/sources/ingest-all`)
  console.log(`  POST /api/v1/projects/:id/sources/cache-check`)
  console.log(`  POST /api/v1/projects/:id/lint/structural`)
  console.log(`  POST /api/v1/projects/:id/lint/semantic`)
  console.log(`  POST /api/v1/projects/:id/dedup/detect`)
  console.log(`  POST /api/v1/projects/:id/dedup/merge`)
  console.log(`  POST /api/v1/projects/:id/dedup/not-duplicate`)
  console.log(`  POST /api/v1/projects/:id/enrich/wikilinks`)
  console.log(`  POST /api/v1/projects/:id/enrich/wikilinks/all`)
  console.log(`  GET  /api/v1/projects/:id/graph`)
  console.log(`  POST /api/v1/projects/:id/graph/search`)
  console.log(`  GET  /api/v1/projects/:id/graph/insights`)
  console.log(`  GET  /api/v1/projects/:id/graph/related`)
  console.log(`  POST /api/v1/projects/:id/sources/delete`)
  console.log(`  POST /api/v1/projects/:id/wiki/pages/delete`)
})
