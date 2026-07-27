/**
 * Adapter: stub chat store replacing Zustand.
 * Only implements what ingest.ts calls via getStore().
 */

let _streamingContent = ""
let _ingestSource: string | null = null

export const useChatStore = {
  getState() {
    return {
      mode: "ingest" as const,
      ingestSource: _ingestSource,
      streamingContent: _streamingContent,

      setMode(_mode: "chat" | "ingest") {},
      setIngestSource(path: string | null) { _ingestSource = path },
      clearMessages() { _streamingContent = "" },
      setStreaming(_b: boolean) {},
      appendStreamToken(token: string) { _streamingContent += token },
      finalizeStream(content: string) {
        console.log("[chat-store] stream finalized:", content.slice(0, 200))
        _streamingContent = ""
      },
      addMessage(role: string, content: string) {
        console.log(`[chat-store] ${role}: ${content.slice(0, 200)}`)
      },
    }
  },
}
