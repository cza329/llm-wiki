/**
 * Adapter: in-memory review store replacing Zustand.
 * Only implements what ingest.ts calls.
 */

export interface ReviewOption {
  label: string
  action: string
}

export interface ReviewItem {
  id: string
  type: "contradiction" | "duplicate" | "missing-page" | "confirm" | "suggestion"
  title: string
  description: string
  sourcePath?: string
  affectedPages?: string[]
  searchQueries?: string[]
  options: ReviewOption[]
  resolved: boolean
  resolvedAction?: string
  createdAt: number
}

let counter = 0
const items: ReviewItem[] = []

export const useReviewStore = {
  getState() {
    return {
      get items() { return items },
      addItem() {},
      addItems(incoming: Omit<ReviewItem, "id" | "resolved" | "createdAt">[]) {
        for (const item of incoming) {
          items.push({
            ...item,
            id: `review-${++counter}`,
            resolved: false,
            createdAt: Date.now(),
          })
        }
      },
      setItems() {},
      resolveItem() {},
      dismissItem() {},
      clearResolved() {},
    }
  },
}
