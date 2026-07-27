import { unlinkSync } from "node:fs";
import { loadConfig } from "./config.js";
import { logger } from "./logger.js";

interface FileTask {
  filePath: string;
  filename: string;
  sendText: (text: string) => Promise<void>;
}

const MAX_CONCURRENCY = 2;

class FileProcessorQueue {
  private queue: FileTask[] = [];
  private running = 0;
  private runningFiles = new Set<string>();

  enqueue(task: FileTask): void {
    this.queue.push(task);
    logger.info("File enqueued", { filename: task.filename, queueSize: this.queue.length, running: this.running });
    this.processNext();
  }

  private processNext(): void {
    while (this.running < MAX_CONCURRENCY && this.queue.length > 0) {
      const task = this.queue.shift()!;
      this.running++;
      this.runningFiles.add(task.filename);
      this.processOne(task)
        .catch((err) => {
          logger.error("File processing unexpected error", { filename: task.filename, error: String(err) });
        })
        .finally(() => {
          this.running--;
          this.runningFiles.delete(task.filename);
          this.processNext();
        });
    }
  }

  getStatus(): { queued: number; running: number; files: Array<{ filename: string; state: "queued" | "running" }> } {
    return {
      queued: this.queue.length,
      running: this.running,
      files: [
        ...this.queue.map(t => ({ filename: t.filename, state: "queued" as const })),
        ...[...this.runningFiles].map(f => ({ filename: f, state: "running" as const })),
      ],
    };
  }

  private async processOne(task: FileTask): Promise<void> {
    const config = loadConfig();
    const baseUrl = config.chatApiUrl.replace(/\/api\/chat$/, "");
    const apiUrl = `${baseUrl}/api/process-file`;

    // Retry logic: max 3 attempts
    const maxRetries = 3;
    let lastError: string = "";

    for (let attempt = 1; attempt <= maxRetries; attempt++) {
      try {
        logger.info("Processing file", { filename: task.filename, apiUrl, attempt });

        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 600000);

        const res = await fetch(apiUrl, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            file_path: task.filePath,
            original_filename: task.filename,
          }),
          signal: controller.signal,
        });

        clearTimeout(timeoutId);

        if (!res.ok) {
          const text = await res.text();
          lastError = `API error: ${res.status} ${text}`;
          logger.error("API response not OK", { status: res.status, body: text, attempt });
          if (attempt < maxRetries) continue;
          throw new Error(lastError);
        }

        const data = (await res.json()) as { success: boolean; message: string };
        await task.sendText(data.message);
        logger.info("File processing complete", { filename: task.filename, success: data.success });
        return; // Success, exit retry loop
      } catch (err) {
        const errMsg = err instanceof Error ? err.message : String(err);
        lastError = errMsg;
        logger.error("File processing attempt failed", {
          filename: task.filename,
          error: errMsg,
          attempt,
        });
        if (attempt < maxRetries) {
          // Wait before retrying
          await new Promise(resolve => setTimeout(resolve, 5000));
        }
      }
    }

    // All retries failed
    await task.sendText(`${task.filename}处理失败：${lastError}`).catch(() => {});
    try { unlinkSync(task.filePath); } catch {}
  }
}

export const fileProcessor = new FileProcessorQueue();
