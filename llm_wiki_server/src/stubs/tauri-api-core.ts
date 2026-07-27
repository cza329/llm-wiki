/**
 * Stub for ALL @tauri-apps/* packages.
 * These packages are only needed by code paths that never execute in server context
 * (claude-cli, codex-cli, embedding, mineru, etc.). We provide no-op implementations.
 */

// @tauri-apps/api/core
export async function invoke(_cmd: string, _args?: Record<string, unknown>): Promise<unknown> {
  throw new Error(`Tauri invoke() called in server context: ${_cmd}`)
}

// @tauri-apps/api/event
export type UnlistenFn = () => void
export async function listen(_event: string, _handler: unknown): Promise<UnlistenFn> {
  return () => {}
}
export async function emit(_event: string, _payload?: unknown): Promise<void> {}

// @tauri-apps/api/window
export function getCurrent(): unknown { return null }
export function getAll(): unknown[] { return [] }

// @tauri-apps/plugin-store
export async function load(_path: string, _opts?: unknown): Promise<unknown> {
  return {
    get: async () => null,
    set: async () => {},
    save: async () => {},
  }
}

// @tauri-apps/plugin-dialog
export async function open(_opts?: unknown): Promise<string | null> { return null }
export async function save(_opts?: unknown): Promise<string | null> { return null }

// @tauri-apps/plugin-opener
export async function openUrl(_url: string): Promise<void> {}
export async function openPath(_path: string): Promise<void> {}

// @tauri-apps/plugin-autostart
export async function enable(): Promise<void> {}
export async function disable(): Promise<void> {}
export async function isEnabled(): Promise<boolean> { return false }
