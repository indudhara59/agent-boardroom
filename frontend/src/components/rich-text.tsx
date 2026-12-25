import type { Source } from "@/lib/tasks";
import { parseRichText, type Inline } from "@/lib/rich-text";

export function RichText({
  text,
  sources,
}: {
  text: string;
  sources: Source[];
}) {
  const inline = (content: Inline[]) =>
    content.map((part, index) => {
      if (part.type === "text") return part.text;
      if (part.type === "bold") return <strong key={index}>{part.text}</strong>;
      const source = sources[part.number - 1];
      if (!source) return null;
      return (
        <a
          key={index}
          href={source.url}
          target="_blank"
          rel="noopener noreferrer"
          title={source.title}
          aria-label={`Source ${part.number}: ${source.title}`}
          className="px-0.5 align-super text-xs text-signal hover:underline"
        >
          {part.number}
        </a>
      );
    });

  return (
    <div className="flex flex-col gap-3 leading-relaxed wrap-anywhere">
      {parseRichText(text).map((block, index) => {
        if (block.type === "heading") {
          return (
            <h4 key={index} className="mt-1 font-semibold">
              {inline(block.content)}
            </h4>
          );
        }
        if (block.type === "paragraph") {
          return <p key={index}>{inline(block.content)}</p>;
        }
        const List = block.isOrdered ? "ol" : "ul";
        return (
          <List
            key={index}
            className={`flex flex-col gap-1.5 pl-5 ${
              block.isOrdered ? "list-decimal" : "list-disc"
            }`}
          >
            {block.items.map((item, position) => (
              <li key={position}>{inline(item)}</li>
            ))}
          </List>
        );
      })}
    </div>
  );
}
