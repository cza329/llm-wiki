/**
 * Adapter: in-memory activity store replacing Zustand.
 * Implements the same API that ingest.ts uses.
 */

export interface ActivityItem {
  id: string
  type: "ingest" | "lint" | "query"
  title: string
  status: "running" | "done" | "error"
  detail: string
  filesWritten: string[]
  createdAt: number
}

interface ActivityState {
  items: ActivityItem[]
  addItem: (item: Omit<ActivityItem, "id" | "createdAt">) => string
  updateItem: (id: string, updates: Partial<Pick<ActivityItem, "status" | "detail" | "filesWritten">>) => void
  appendDetail: (id: string, text: string) => void
  clearDone: () => void
}

let counter = 0
const items: ActivityItem[] = []

// Event listeners for progress tracking
type Listener = (items: ActivityItem[]) => void
const listeners = new Set<Listener>()

export function onActivityChange(fn: Listener): () => void {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

function notify() {
  for (const fn of listeners) fn([...items])
}

export const useActivityStore = {
  getState(): ActivityState {
    return {
      get items() { return items },
      addItem(item) {
        const id = `activity-${++counter}`
        const entry: ActivityItem = { ...item, id, createdAt: Date.now() }
        items.unshift(entry)
        notify()
        return id
      },
      updateItem(id, updates) {
        const idx = items.findIndex(i => i.id === id)
        if (idx >= 0) Object.assign(items[idx], updates)
        notify()
      },
      appendDetail(id, text) {
        const item = items.find(i => i.id === id)
        if (item) item.detail += text
        notify()
      },
      clearDone() {
        const running = items.filter(i => i.status === "running")
        items.length = 0
        items.push(...running)
        notify()
      },
    }
  },
}
