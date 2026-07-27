import { listen, invoke } from "./tauri-api-core-DyHa02XP.js";
function createClaudeCodeStreamParser() {
  let sawDelta = false;
  let emittedFromAssistant = "";
  return function parseLine(rawLine) {
    const line = rawLine.trim();
    if (!line) return null;
    let evt;
    try {
      evt = JSON.parse(line);
    } catch {
      return null;
    }
    if (!evt || typeof evt !== "object") return null;
    const obj = evt;
    const type = obj.type;
    if (type === "stream_event") {
      const event = obj.event;
      if (event?.type === "content_block_delta") {
        const delta = event.delta;
        if (delta?.type === "text_delta" && typeof delta.text === "string") {
          sawDelta = true;
          return delta.text;
        }
      }
      return null;
    }
    if (type === "assistant") {
      const message = obj.message;
      const content = message?.content;
      if (!Array.isArray(content)) return null;
      const text = content.map((c) => {
        const cc = c;
        return cc.type === "text" && typeof cc.text === "string" ? cc.text : "";
      }).join("");
      if (!text) return null;
      if (sawDelta) {
        return null;
      }
      if (text.startsWith(emittedFromAssistant)) {
        const novel = text.slice(emittedFromAssistant.length);
        emittedFromAssistant = text;
        return novel || null;
      }
      emittedFromAssistant = text;
      return text;
    }
    return null;
  };
}
async function streamClaudeCodeCli(config, messages, callbacks, signal, overrides) {
  const { onToken, onDone, onError } = callbacks;
  const streamId = crypto.randomUUID();
  const parse = createClaudeCodeStreamParser();
  let unlistenData;
  let unlistenDone;
  let finished = false;
  let aborted = signal?.aborted ?? false;
  let emittedToken = false;
  let resolveCompletion = () => {
  };
  const completion = new Promise((resolve) => {
    resolveCompletion = resolve;
  });
  const UNPARSED_BUFFER_CAP = 4096;
  const unparsedLines = [];
  let unparsedSize = 0;
  function captureUnparsed(line) {
    if (unparsedSize >= UNPARSED_BUFFER_CAP) return;
    const trimmed = line.trim();
    if (trimmed.length === 0) return;
    unparsedLines.push(line);
    unparsedSize += line.length + 1;
  }
  const cleanup = () => {
    unlistenData?.();
    unlistenDone?.();
  };
  const finishWith = (cb) => {
    if (finished) return;
    finished = true;
    cleanup();
    cb();
    resolveCompletion();
  };
  const abortListener = () => {
    aborted = true;
    void invoke("claude_cli_kill").catch(() => {
    });
    finishWith(onDone);
  };
  if (aborted) {
    finishWith(onDone);
    return;
  }
  signal?.addEventListener("abort", abortListener);
  try {
    unlistenData = await listen(`claude-cli:${streamId}`, (event) => {
      const token = parse(event.payload);
      if (token !== null) {
        emittedToken = true;
        onToken(token);
      } else {
        captureUnparsed(event.payload);
      }
    });
    if (aborted || finished) {
      cleanup();
      return;
    }
    unlistenDone = await listen(
      `claude-cli:${streamId}:done`,
      (event) => {
        const code = event.payload?.code;
        const stderr = event.payload?.stderr?.trim() ?? "";
        if (code !== null && code !== void 0 && code !== 0) {
          finishWith(
            () => onError(
              new Error(buildExitError(code, stderr, unparsedLines.join("\n")))
            )
          );
        } else if (!emittedToken) {
          const details = stderr || unparsedLines.join("\n").trim();
          finishWith(
            () => onError(new Error(
              details ? `Claude Code CLI completed but returned no content:
${details}` : "Claude Code CLI completed but returned no content. Try running `claude -p` in a terminal to inspect the output, or switch to the Anthropic API in Settings."
            ))
          );
        } else {
          finishWith(onDone);
        }
      }
    );
    if (aborted || finished) {
      cleanup();
      return;
    }
    const payload = {
      streamId,
      model: config.model,
      messages,
      isolateLocalConfig: config.localCliIsolation === true
    };
    await invoke("claude_cli_spawn", payload);
    if (aborted || signal?.aborted) {
      aborted = true;
      await invoke("claude_cli_kill", { streamId }).catch(() => {
      });
      finishWith(onDone);
      return;
    }
    await completion;
  } catch (err) {
    finishWith(() => {
      const message = err instanceof Error ? err.message : String(err);
      if (/not found|No such file|executable file not found/i.test(message)) {
        onError(new Error(
          "Claude Code CLI not found. Install `claude` (https://www.anthropic.com/claude-code) or pick a different provider."
        ));
      } else {
        onError(err instanceof Error ? err : new Error(message));
      }
    });
  } finally {
    signal?.removeEventListener("abort", abortListener);
  }
}
function buildExitError(code, stderr, unparsedStdout = "") {
  if (/unauthenticated|please.*log\s*in|authentication.*failed/i.test(stderr)) {
    return [
      "Claude Code CLI is not authenticated.",
      "Please open a terminal and run `claude` to complete the OAuth login,",
      "then retry. (LLM Wiki only spawns the binary — it can't run the",
      "login flow on your behalf.)",
      stderr ? `

— stderr —
${stderr}` : ""
    ].join(" ").trim();
  }
  if (stderr) {
    return `claude CLI exited with code ${code}: ${stderr}`;
  }
  if (unparsedStdout.trim()) {
    return [
      `claude CLI exited with code ${code} (no stderr).`,
      "Captured stdout output that LLM Wiki couldn't parse — pasting it",
      "here so you can see what the CLI actually emitted:\n",
      unparsedStdout.trim()
    ].join(" ");
  }
  return [
    `claude CLI exited silently with code ${code}.`,
    "No stdout or stderr was captured — try running `claude -p` in a",
    "terminal with the same prompt to see what's wrong, or switch to",
    "the official Anthropic API in Settings."
  ].join(" ");
}
export {
  buildExitError,
  createClaudeCodeStreamParser,
  streamClaudeCodeCli
};
//# sourceMappingURL=claude-cli-transport-CzXPSWAq.js.map
