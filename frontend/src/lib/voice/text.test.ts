import { expect, test } from "vitest";
import { fixNames, isEcho, splitSentences } from "./text";

test("text is split into sentences that can be spoken", () => {
  expect(splitSentences("Yes. It costs 3.5 euros! Why not?", "en")).toEqual([
    "Yes.",
    "It costs 3.5 euros!",
    "Why not?",
  ]);
  expect(splitSentences("...", "en")).toEqual([]);
});

test("very long sentences are cut at a space", () => {
  const parts = splitSentences("word ".repeat(150), "en");
  expect(parts.length).toBeGreaterThan(1);
  expect(parts.every((part) => part.length <= 300)).toBe(true);
  expect(parts.join(" ")).toBe("word ".repeat(150).trim());
});

test("the agents' own words are recognised as an echo", () => {
  const spoken = "Let students report free spots by hand. It is a small page.";
  expect(isEcho("students report free spots", spoken)).toBe(true);
  expect(isEcho("students report three spots by hand", spoken)).toBe(true);
  expect(isEcho("stop", spoken)).toBe(false);
  expect(isEcho("what about the budget", spoken)).toBe(false);
});

test("misheard names are corrected, but only as whole words", () => {
  expect(fixNames("inez and Lio, what does maia's team think?")).toBe(
    "Ines and Leo, what does maia's team think?",
  );
  expect(fixNames("a million leopards")).toBe("a million leopards");
});
