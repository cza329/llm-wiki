import { defineConfig } from "vite"
import { resolve } from "path"

const tauriStub = resolve(__dirname, "src/stubs/tauri-api-core.ts")

export default defineConfig({
  build: {
    outDir: "dist-server",
    lib: {
      entry: resolve(__dirname, "src/server.ts"),
      formats: ["esm"],
      fileName: () => "server.mjs",
    },
    rollupOptions: {
      external: [
        "express",
        "cors",
        "js-yaml",
        "jszip",
        "pdf-parse",
        "graphology",
        "graphology-communities-louvain",
        /^node:/,
      ],
      output: {
        format: "esm",
      },
    },
    target: "node20",
    minify: false,
    sourcemap: true,
  },
  resolve: {
    alias: [
      // Our adapters take priority over original llm_wiki code
      { find: "@/commands", replacement: resolve(__dirname, "src/commands") },
      { find: "@/stores", replacement: resolve(__dirname, "src/stores") },
      { find: "@/lib/extract-source-images", replacement: resolve(__dirname, "src/lib/extract-source-images.ts") },
      { find: "@/lib/image-caption-pipeline", replacement: resolve(__dirname, "src/lib/image-caption-pipeline.ts") },
      { find: "@/lib/embedding", replacement: resolve(__dirname, "src/lib/embedding-bridge.ts") },
      { find: "@/lib/ingest-queue", replacement: resolve(__dirname, "src/lib/ingest-queue.ts") },
      // Stub all @tauri-apps/* packages
      { find: /^@tauri-apps\/api\/(.+)/, replacement: tauriStub },
      { find: /^@tauri-apps\/plugin-(.+)/, replacement: tauriStub },
      // Everything else resolves to vendored llm_wiki source (copied to vendor/llm_wiki_src)
      { find: "@", replacement: resolve(__dirname, "vendor/llm_wiki_src") },
    ],
  },
})
