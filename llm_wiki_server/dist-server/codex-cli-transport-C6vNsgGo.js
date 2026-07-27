import { listen, invoke } from "./tauri-api-core-DyHa02XP.js";
function parseCodexCliLine(rawLine) {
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
  if (obj.type !== "item.completed") return null;
  const item = obj.item;
  if (item?.type !== "agent_message") return null;
  return typeof item.text === "string" && item.text.length > 0 ? item.text : null;
}
function contentToText(content) {
  if (typeof content === "string") return content;
  return content.map((block) => {
    if (block.type === "text") return block.text;
    return `[Image omitted: ${block.mediaType}]`;
  }).join("\n");
}
function escapePromptContent(text) {
  return text.replace(
    /<\/?[A-Z_][A-Z0-9_]*>/gi,
    (tag) => tag.replace(/</g, "&lt;").replace(/>/g, "&gt;")
  );
}
function buildPrompt(messages) {
  return messages.map((message) => {
    const role = message.role.toUpperCase();
    return `<${role}>
${escapePromptContent(contentToText(message.content))}
</${role}>`;
  }).join("\n\n");
}
async function streamCodexCli(config, messages, callbacks, signal, overrides) {
  const { onToken, onDone, onError } = callbacks;
  const streamId = crypto.randomUUID();
  let unlistenData;
  let unlistenDone;
  let finished = false;
  let aborted = signal?.aborted ?? false;
  let emittedAgentMessage = false;
  let resolveCompletion = () => {
  };
  const completion = new Promise((resolve) => {
    resolveCompletion = resolve;
  });
  const unparsedLines = [];
  let unparsedSize = 0;
  function captureUnparsed(line) {
    if (unparsedSize >= 4096) return;
    const trimmed = line.trim();
    if (!trimmed) return;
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
  const replayAgentMessagesFromStdout = (stdout) => {
    if (!stdout) return;
    for (const line of stdout.split(/\r?\n/)) {
      const token = parseCodexCliLine(line);
      if (token !== null) {
        emittedAgentMessage = true;
        onToken(token);
      }
    }
  };
  const abortListener = () => {
    aborted = true;
    void invoke("codex_cli_kill").catch(() => {
    });
    finishWith(onDone);
  };
  if (aborted) {
    finishWith(onDone);
    return;
  }
  signal?.addEventListener("abort", abortListener);
  try {
    unlistenData = await listen(`codex-cli:${streamId}`, (event) => {
      const token = parseCodexCliLine(event.payload);
      if (token !== null) {
        emittedAgentMessage = true;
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
      `codex-cli:${streamId}:done`,
      (event) => {
        const code = event.payload?.code;
        const stderr = event.payload?.stderr?.trim() ?? "";
        const stdout = event.payload?.stdout ?? "";
        if (code !== null && code !== void 0 && code !== 0) {
          const details = stderr || stdout.trim() || unparsedLines.join("\n");
          finishWith(
            () => onError(new Error(
              details ? `Codex CLI exited with code ${code}:
${details}` : `Codex CLI exited with code ${code}. Run \`codex\` in a terminal to inspect the problem.`
            ))
          );
        } else {
          if (!emittedAgentMessage) replayAgentMessagesFromStdout(stdout);
          if (!emittedAgentMessage) {
            const details = stdout.trim() || unparsedLines.join("\n").trim();
            finishWith(
              () => onError(new Error(
                details ? `Codex CLI completed but did not emit an agent_message. Raw output:
${details}` : "Codex CLI completed but did not emit an agent_message. Run `codex exec --json` in a terminal to inspect the provider output."
              ))
            );
          } else {
            finishWith(onDone);
          }
        }
      }
    );
    if (aborted || finished) {
      cleanup();
      return;
    }
    if (aborted) return;
    const payload = {
      streamId,
      model: config.model,
      prompt: buildPrompt(messages),
      isolateLocalConfig: config.localCliIsolation === true,
      timeoutMinutes: config.codexCliTimeoutMinutes
    };
    await invoke("codex_cli_spawn", payload);
    if (aborted || signal?.aborted) {
      aborted = true;
      await invoke("codex_cli_kill", { streamId }).catch(() => {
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
          "Codex CLI not found. Install `codex` with `npm install -g @openai/codex` or pick a different provider."
        ));
      } else {
        onError(err instanceof Error ? err : new Error(message));
      }
    });
  } finally {
    signal?.removeEventListener("abort", abortListener);
  }
}
export {
  buildPrompt,
  parseCodexCliLine,
  streamCodexCli
};
//# sourceMappingURL=codex-cli-transport-C6vNsgGo.js.map
