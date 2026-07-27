// connect/src/cli/router.ts
import {
  KNOWN_COMMANDS,
  SYNC_COMMANDS,
  EASTER_DIGITS,
  EASTER_TEXTS,
  type ParsedCommand,
  type CommandName,
  type EasterDigit,
} from "./types.js";

const KNOWN_SET = new Set<string>(KNOWN_COMMANDS);
const SYNC_SET = new Set<string>(SYNC_COMMANDS);
const EASTER_DIGIT_SET = new Set<string>(EASTER_DIGITS);

function isRepeatedDigit(seg: string, digit: string): boolean {
  return seg.length > 0 && new RegExp(`^${digit}+$`).test(seg);
}

function tryStandaloneEaster(trimmed: string): EasterDigit | null {
  if (trimmed.length < 2) return null;
  const d = trimmed[1];
  if (!EASTER_DIGIT_SET.has(d)) return null;
  return new RegExp(`^/${d}+$`).test(trimmed) ? (d as EasterDigit) : null;
}

export function tryParseCommand(text: string): ParsedCommand | null {
  const trimmed = text.trim();
  if (!trimmed.startsWith("/")) return null;
  if (trimmed === "/") return { type: "empty" };

  const standaloneDigit = tryStandaloneEaster(trimmed);
  if (standaloneDigit) return { type: "easter", digit: standaloneDigit };

  // Strip leading "/", split on "/" everywhere. Each segment may be "cmd"
  // or "cmd arg". Chain arg is taken from the last segment with a space
  // (so "/top 3/ls" → cmds=[top, ls], arg="3";
  //  "/check/kg/fix extra" preserves old behavior with arg="extra").
  const body = trimmed.slice(1);
  const rawSegments = body.split("/");
  const cmdNames: string[] = [];
  let arg: string | null = null;
  for (const seg of rawSegments) {
    if (!seg) continue;
    // Easter-egg segment
    const firstChar = seg[0];
    if (EASTER_DIGIT_SET.has(firstChar) && isRepeatedDigit(seg, firstChar)) {
      cmdNames.push(firstChar);
      continue;
    }
    const spaceIdx = seg.search(/\s/);
    const cmd = (spaceIdx >= 0 ? seg.slice(0, spaceIdx) : seg).toLowerCase();
    cmdNames.push(cmd);
    if (spaceIdx >= 0) {
      arg = seg.slice(spaceIdx + 1).trim();
    }
  }
  if (cmdNames.length === 0) return { type: "empty" };

  for (const c of cmdNames) {
    if (!KNOWN_SET.has(c)) {
      return { type: "unknown", cmd: c };
    }
  }

  return {
    type: "chain",
    commands: cmdNames as CommandName[],
    arg: arg || null,
  };
}

export function randomEaster(digit: EasterDigit): string {
  const texts = EASTER_TEXTS[digit];
  return texts[Math.floor(Math.random() * texts.length)];
}

export function isSyncChain(commands: string[]): boolean {
  return commands.length === 1 && SYNC_SET.has(commands[0]);
}
