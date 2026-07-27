/**
 * Stub for research-store used by deep-research.ts.
 * In-memory task tracking for deep research operations.
 */

export interface ResearchTask {
  id: string
  topic: string
  status: "queued" | "running" | "done" | "error"
  detail?: string
  resultPath?: string
  createdAt: number
}

const tasks: Map<string, ResearchTask> = new Map()
let taskCounter = 0

export const useResearchStore = {
  getState() {
    return {
      tasks: Array.from(tasks.values()),
      addTask(task: Partial<ResearchTask> & { topic: string }) {
        const id = `research-${++taskCounter}`
        const t: ResearchTask = {
          id,
          topic: task.topic,
          status: task.status ?? "queued",
          detail: task.detail,
          createdAt: Date.now(),
        }
        tasks.set(id, t)
        return id
      },
      updateTask(id: string, updates: Partial<ResearchTask>) {
        const t = tasks.get(id)
        if (t) Object.assign(t, updates)
      },
      removeTask(id: string) {
        tasks.delete(id)
      },
      getNextQueued(): ResearchTask | undefined {
        for (const t of tasks.values()) {
          if (t.status === "queued") return t
        }
        return undefined
      },
      getRunningCount(): number {
        let c = 0
        for (const t of tasks.values()) {
          if (t.status === "running") c++
        }
        return c
      },
    }
  },
}
