import { siteName, type Source } from "@/lib/tasks";

export function SourceList({ sources }: { sources: Source[] }) {
  if (sources.length === 0) return null;
  return (
    <div>
      <h4 className="text-sm text-muted">Sources</h4>
      <ol className="mt-1 flex list-decimal flex-col gap-1.5 pl-5 text-sm">
        {sources.map(({ title, url }) => (
          <li key={url} className="wrap-anywhere">
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              className="underline underline-offset-4 hover:text-signal"
            >
              {title}
            </a>{" "}
            <span className="text-muted">{siteName(url)}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
