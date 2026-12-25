import { expect, test } from "vitest";
import { parseRichText } from "./rich-text";

test("headings, paragraphs, lists, bold words and sources are read", () => {
  const blocks = parseRichText(
    "## Costs\nIt is\n**cheap** [1].\n\n- One\n- Two [2]\n1. First",
  );
  expect(blocks).toEqual([
    { type: "heading", content: [{ type: "text", text: "Costs" }] },
    {
      type: "paragraph",
      content: [
        { type: "text", text: "It is " },
        { type: "bold", text: "cheap" },
        { type: "source", number: 1 },
        { type: "text", text: "." },
      ],
    },
    {
      type: "list",
      isOrdered: false,
      items: [
        [{ type: "text", text: "One" }],
        [
          { type: "text", text: "Two" },
          { type: "source", number: 2 },
        ],
      ],
    },
    {
      type: "list",
      isOrdered: true,
      items: [[{ type: "text", text: "First" }]],
    },
  ]);
});

test("links and HTML stay plain text", () => {
  const text = "<b>x</b> [click](https://evil.example)";
  expect(parseRichText(text)).toEqual([
    { type: "paragraph", content: [{ type: "text", text }] },
  ]);
});
