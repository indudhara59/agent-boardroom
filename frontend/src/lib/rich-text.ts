export type Inline =
  | { type: "text"; text: string }
  | { type: "bold"; text: string }
  | { type: "source"; number: number };

export type Block =
  | { type: "heading"; content: Inline[] }
  | { type: "paragraph"; content: Inline[] }
  | { type: "list"; isOrdered: boolean; items: Inline[][] };

/**
 * Reads the few markdown features that agents use in written results. Everything else,
 * including HTML and links, stays plain text, so a result cannot smuggle anything in.
 */
export function parseRichText(text: string): Block[] {
  const blocks: Block[] = [];
  let paragraph: string[] = [];

  function endParagraph() {
    if (paragraph.length > 0) {
      blocks.push({
        type: "paragraph",
        content: parseInline(paragraph.join(" ")),
      });
    }
    paragraph = [];
  }

  for (const line of text.split("\n").map((raw) => raw.trim())) {
    const heading = /^#{1,6}\s+(.+)$/.exec(line);
    const item = /^(?:[-*•]|(\d+)[.)])\s+(.+)$/.exec(line);
    if (heading) {
      endParagraph();
      blocks.push({ type: "heading", content: parseInline(heading[1]) });
    } else if (item) {
      endParagraph();
      const isOrdered = item[1] !== undefined;
      const last = blocks.at(-1);
      if (last?.type === "list" && last.isOrdered === isOrdered) {
        last.items.push(parseInline(item[2]));
      } else {
        blocks.push({ type: "list", isOrdered, items: [parseInline(item[2])] });
      }
    } else if (line === "") {
      endParagraph();
    } else {
      paragraph.push(line);
    }
  }
  endParagraph();
  return blocks;
}

function parseInline(text: string): Inline[] {
  return (
    text
      // Keeps a source number on the same line as the word before it.
      .replace(/\s+(?=\[\d+\])/g, "")
      .split(/(\*\*.+?\*\*|\[\d+\])/)
      .filter((part) => part !== "")
      .map((part) => {
        const source = /^\[(\d+)\]$/.exec(part);
        if (source) return { type: "source", number: Number(source[1]) };
        const bold = /^\*\*(.+)\*\*$/.exec(part);
        if (bold) return { type: "bold", text: bold[1] };
        return { type: "text", text: part };
      })
  );
}
