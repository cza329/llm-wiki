// connect/src/cli/router.test.ts
import { strict as assert } from "node:assert";
import { test } from "node:test";
import { tryParseCommand, randomEaster, isSyncChain } from "./router.js";
import {
  EASTER_TEXTS,
  EASTER_DIGITS,
  SYNC_COMMANDS,
  KNOWN_COMMANDS,
} from "./types.js";

test("plain text returns null", () => {
  assert.equal(tryParseCommand("hello world"), null);
});

test("only slash returns empty", () => {
  assert.deepEqual(tryParseCommand("/"), { type: "empty" });
  assert.deepEqual(tryParseCommand("  /  "), { type: "empty" });
});

test("single /9 is easter", () => {
  assert.deepEqual(tryParseCommand("/9"), { type: "easter", digit: "9" });
  assert.deepEqual(tryParseCommand("/9999"), { type: "easter", digit: "9" });
});

test("other easter digits standalone", () => {
  assert.deepEqual(tryParseCommand("/8"), { type: "easter", digit: "8" });
  assert.deepEqual(tryParseCommand("/888"), { type: "easter", digit: "8" });
  assert.deepEqual(tryParseCommand("/7"), { type: "easter", digit: "7" });
  assert.deepEqual(tryParseCommand("/77"), { type: "easter", digit: "7" });
  assert.deepEqual(tryParseCommand("/6"), { type: "easter", digit: "6" });
  assert.deepEqual(tryParseCommand("/666"), { type: "easter", digit: "6" });
});

test("unknown command", () => {
  assert.deepEqual(tryParseCommand("/foobar"), { type: "unknown", cmd: "foobar" });
});

test("help lowercased", () => {
  assert.deepEqual(tryParseCommand("/HELP"), {
    type: "chain", commands: ["help"], arg: null,
  });
});

test("help with ignored args", () => {
  assert.deepEqual(tryParseCommand("/help extra args"), {
    type: "chain", commands: ["help"], arg: "extra args",
  });
});

test("chain /ls/check/kg/fix with topic arg", () => {
  assert.deepEqual(tryParseCommand("/ls/check/kg/fix topic with spaces"), {
    type: "chain",
    commands: ["ls", "check", "kg", "fix"],
    arg: "topic with spaces",
  });
});

test("empty segments filtered", () => {
  assert.deepEqual(tryParseCommand("/ls//check"), {
    type: "chain", commands: ["ls", "check"], arg: null,
  });
});

test("unknown command in chain returns unknown", () => {
  assert.deepEqual(tryParseCommand("/ls/foobar/check"), {
    type: "unknown", cmd: "foobar",
  });
});

test("9 mixed with other chars is not easter", () => {
  assert.deepEqual(tryParseCommand("/99a"), { type: "unknown", cmd: "99a" });
});

test("non-easter digit like /55 is unknown", () => {
  assert.deepEqual(tryParseCommand("/55"), { type: "unknown", cmd: "55" });
});

test("randomEaster returns a string from each digit's list", () => {
  for (const digit of EASTER_DIGITS) {
    for (let i = 0; i < 20; i++) {
      const text = randomEaster(digit);
      assert.ok(
        EASTER_TEXTS[digit].includes(text),
        `digit ${digit}: unexpected text ${text}`,
      );
    }
  }
});

test("isSyncChain true for single sync command", () => {
  for (const cmd of SYNC_COMMANDS) {
    assert.equal(isSyncChain([cmd]), true);
  }
});

test("isSyncChain false for async commands", () => {
  const asyncCmds = KNOWN_COMMANDS.filter(c => !(SYNC_COMMANDS as readonly string[]).includes(c));
  for (const cmd of asyncCmds) {
    assert.equal(isSyncChain([cmd]), false);
  }
});

test("isSyncChain false for multi-command chain", () => {
  assert.equal(isSyncChain(["help", "check"]), false);
  assert.equal(isSyncChain([]), false);
});

test("all-empty-segments input returns empty", () => {
  assert.deepEqual(tryParseCommand("///"), { type: "empty" });
});

test("easter /9 normalizes to canonical step in chain", () => {
  assert.deepEqual(tryParseCommand("/9/ls/help"), {
    type: "chain", commands: ["9", "ls", "help"], arg: null,
  });
});

test("easter /99 normalizes to canonical step in chain", () => {
  assert.deepEqual(tryParseCommand("/99/ls"), {
    type: "chain", commands: ["9", "ls"], arg: null,
  });
});

test("other easter digits normalize in chains", () => {
  assert.deepEqual(tryParseCommand("/88/ls"), {
    type: "chain", commands: ["8", "ls"], arg: null,
  });
  assert.deepEqual(tryParseCommand("/ls/77/help"), {
    type: "chain", commands: ["ls", "7", "help"], arg: null,
  });
  assert.deepEqual(tryParseCommand("/666/check"), {
    type: "chain", commands: ["6", "check"], arg: null,
  });
});
