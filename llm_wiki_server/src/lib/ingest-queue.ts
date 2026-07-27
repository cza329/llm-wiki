/**
 * Persistent serial ingest queue.
 * Faithful TypeScript translation of llm_wiki/src/lib/ingest-queue.ts.
 *
 * Features:
 *   - Persistent to .llm-wiki/ingest-queue.json
 *   - Serial processing (one task at a time)
 *   - Crash recovery: processing → pending on restore
 *   - Cancel / retry / cancelAll
 *   - MAX_RETRIES = 3
 */
import * as fs from "node:fs/promises"
import * as nodePath from "node:path"
import * as nodeCrypto from "node:crypto"

// ── Types ──────────────────────────────────────────────────────────────────

export interface IngestTask {
  id: string
  projectId: string
  sourcePath: string
  folderContext?: string
  status: "pending" | "processing" | "done" | "failed"
  addedAt: number
  error?: string
  retryCount: number
  filesWritten?: string[]
}

interface QueueState {
  tasks: IngestTask[]
  processing: boolean
}

// ── Constants ──────────────────────────────────────────────────────────────

const MAX_RETRIES = 3
const QUEUE_FILENAME = "ingest-queue.json"

// ── State ──────────────────────────────────────────────────────────────────

let state: QueueState = { tasks: [], processing: false }
let currentProjectId = ""
let abortController: AbortController | null = null
let onProcessTask: ((task: IngestTask, signal: AbortSignal) => Promise<string[]>) | null = null

// ── Persistence ────────────────────────────────────────────────────────────

function queuePath(projectPath: string): string {
  return nodePath.join(projectPath, ".llm-wiki", QUEUE_FILENAME)
}

async function loadState(projectPath: string): Promise<void> {
  const path = queuePath(projectPath)
  try {
    const raw = await fs.readFile(path, "utf-8")
    const parsed = JSON.parse(raw) as QueueState
    state = parsed
    // Crash recovery: reset processing tasks to pending
    for (const task of state.tasks) {
      if (task.status === "processing") {
        task.status = "pending"
      }
    }
  } catch {
    state = { tasks: [], processing: false }
  }
}

async function saveState(projectPath: string): Promise<void> {
  const path = queuePath(projectPath)
  await fs.mkdir(nodePath.dirname(path), { recursive: true })
  await fs.writeFile(path, JSON.stringify(state, null, 2), "utf-8")
}

// ── Public API ─────────────────────────────────────────────────────────────

export function setTaskProcessor(
  processor: (task: IngestTask, signal: AbortSignal) => Promise<string[]>,
): void {
  onProcessTask = processor
}

export async function enqueueIngest(
  projectPath: string,
  sourcePath: string,
  folderContext?: string,
): Promise<string> {
  const id = nodeCrypto.randomBytes(4).toString("hex")
  const task: IngestTask = {
    id,
    projectId: nodePath.basename(projectPath),
    sourcePath,
    folderContext,
    status: "pending",
    addedAt: Date.now(),
    retryCount: 0,
  }

  currentProjectId = task.projectId
  await loadState(projectPath)
  state.tasks.push(task)
  await saveState(projectPath)

  // Start processing if not already
  processNext(projectPath)

  return id
}

export async function enqueueBatch(
  projectPath: string,
  files: Array<{ path: string; name: string }>,
): Promise<string[]> {
  const ids: string[] = []
  await loadState(projectPath)
  currentProjectId = nodePath.basename(projectPath)

  for (const file of files) {
    const id = nodeCrypto.randomBytes(4).toString("hex")
    const task: IngestTask = {
      id,
      projectId: currentProjectId,
      sourcePath: file.path,
      folderContext: nodePath.dirname(file.path),
      status: "pending",
      addedAt: Date.now(),
      retryCount: 0,
    }
    state.tasks.push(task)
    ids.push(id)
  }

  await saveState(projectPath)
  processNext(projectPath)
  return ids
}

async function processNext(projectPath: string): Promise<void> {
  if (state.processing) return
  if (!onProcessTask) return

  const nextTask = state.tasks.find((t) => t.status === "pending")
  if (!nextTask) return

  state.processing = true
  nextTask.status = "processing"
  await saveState(projectPath)

  abortController = new AbortController()

  try {
    const filesWritten = await onProcessTask(nextTask, abortController.signal)
    nextTask.status = "done"
    nextTask.filesWritten = filesWritten
    await saveState(projectPath)
  } catch (e: any) {
    if (e.name === "AbortError") {
      console.log(`[ingest-queue] Aborted: ${nextTask.sourcePath}`)
      nextTask.status = "failed"
      nextTask.error = "Cancelled"
      await saveState(projectPath)
    } else {
      console.error(`[ingest-queue] Failed: ${nextTask.sourcePath}: ${e.message}`)
      nextTask.retryCount++
      if (nextTask.retryCount < MAX_RETRIES) {
        nextTask.status = "pending"
      } else {
        nextTask.status = "failed"
        nextTask.error = e.message
      }
      await saveState(projectPath)
    }
  } finally {
    state.processing = false
    abortController = null
  }

  // Process next task
  processNext(projectPath)
}

export async function cancelTask(projectPath: string, taskId: string): Promise<void> {
  await loadState(projectPath)
  const task = state.tasks.find((t) => t.id === taskId)
  if (!task) return

  if (task.status === "processing" && abortController) {
    abortController.abort()
  }

  task.status = "failed"
  task.error = "Cancelled by user"
  await saveState(projectPath)
}

export async function retryTask(projectPath: string, taskId: string): Promise<void> {
  await loadState(projectPath)
  const task = state.tasks.find((t) => t.id === taskId)
  if (!task || task.status !== "failed") return

  task.status = "pending"
  task.retryCount = 0
  task.error = ""
  await saveState(projectPath)
  processNext(projectPath)
}

export async function cancelAllTasks(projectPath: string): Promise<void> {
  if (abortController) {
    abortController.abort()
  }
  await loadState(projectPath)
  for (const task of state.tasks) {
    if (task.status === "pending" || task.status === "processing") {
      task.status = "failed"
      task.error = "Cancelled by user"
    }
  }
  state.processing = false
  await saveState(projectPath)
}

export function getQueue(): IngestTask[] {
  return state.tasks
}

export function getQueueSummary() {
  const tasks = state.tasks
  return {
    pending: tasks.filter((t) => t.status === "pending").length,
    processing: tasks.filter((t) => t.status === "processing").length,
    failed: tasks.filter((t) => t.status === "failed").length,
    done: tasks.filter((t) => t.status === "done").length,
    total: tasks.length,
  }
}

export async function restoreQueue(projectPath: string): Promise<void> {
  await loadState(projectPath)
  processNext(projectPath)
}

export async function pauseQueue(): Promise<void> {
  if (abortController) {
    abortController.abort()
  }
  // Reset processing tasks to pending
  for (const task of state.tasks) {
    if (task.status === "processing") {
      task.status = "pending"
    }
  }
  state.processing = false
}

export function clearQueueState(): void {
  state = { tasks: [], processing: false }
}
