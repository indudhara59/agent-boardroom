import { useState } from "react";
import { loadAccessCode } from "@/lib/access-code";
import { downloadDocument } from "@/lib/api";
import {
  DOCUMENT_KINDS,
  FILE_FORMATS,
  fileName,
  kindLabel,
  type DocumentKind,
  type FileFormat,
  type WrittenDocument,
} from "@/lib/documents";
import { RichText } from "./rich-text";
import { SourceList } from "./source-list";

export function DocumentList({
  documents,
  isLive,
  onWrite,
  onRetry,
}: {
  documents: WrittenDocument[];
  isLive: boolean;
  /** Without it, documents can only be read, as in a recording. */
  onWrite?: (kind: DocumentKind) => void;
  onRetry: (id: number) => void;
}) {
  const [openId, setOpenId] = useState<number | null>(null);
  const writing = documents.filter(({ status }) => status === "writing");

  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4">
      {onWrite ? (
        <>
          <p className="text-sm text-muted">
            Maya writes it from the conversation, your decisions and the results
            of the tasks.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            {DOCUMENT_KINDS.map(({ id, label }) => (
              <button
                key={id}
                type="button"
                onClick={() => onWrite(id)}
                disabled={!isLive || writing.some(({ kind }) => kind === id)}
                className="button-quiet button-small"
              >
                {label}
              </button>
            ))}
          </div>
        </>
      ) : (
        documents.length === 0 && (
          <p className="text-center text-muted">No documents yet</p>
        )
      )}
      <ul className="mt-5 divide-y divide-line">
        {documents.toReversed().map((document) => (
          <li key={document.id} className="py-4">
            <DocumentEntry
              document={document}
              isOpen={document.id === openId}
              isLive={isLive}
              canDownload={onWrite !== undefined}
              onToggle={() =>
                setOpenId(document.id === openId ? null : document.id)
              }
              onRetry={() => onRetry(document.id)}
            />
          </li>
        ))}
      </ul>
    </div>
  );
}

function DocumentEntry({
  document,
  isOpen,
  isLive,
  canDownload,
  onToggle,
  onRetry,
}: {
  document: WrittenDocument;
  isOpen: boolean;
  isLive: boolean;
  canDownload: boolean;
  onToggle: () => void;
  onRetry: () => void;
}) {
  const label = kindLabel(document.kind);

  if (document.status === "writing") {
    return (
      <p role="status">
        {label}: <span className="text-signal">Maya is writing…</span>
      </p>
    );
  }
  if (document.status === "failed" || document.content === null) {
    return (
      <div className="flex items-center gap-3">
        <p className="flex-1">
          {label}: <span className="text-bad">could not be written</span>
        </p>
        <button
          type="button"
          onClick={onRetry}
          disabled={!isLive}
          className="button-quiet button-small"
        >
          Try again
        </button>
      </div>
    );
  }
  return (
    <article>
      <h3 className="font-medium wrap-anywhere">{document.title}</h3>
      <p className="mt-0.5 text-sm text-muted">{label}</p>
      <Actions
        document={document}
        isOpen={isOpen}
        canDownload={canDownload}
        onToggle={onToggle}
      />
      {isOpen && (
        <div className="mt-4 flex flex-col gap-4">
          <div className="text-sm text-muted">
            {document.details.map((detail, index) => (
              <p key={index} className="wrap-anywhere">
                {detail}
              </p>
            ))}
          </div>
          <RichText text={document.content} sources={document.sources} />
          <SourceList sources={document.sources} />
        </div>
      )}
    </article>
  );
}

function Actions({
  document,
  isOpen,
  canDownload,
  onToggle,
}: {
  document: WrittenDocument;
  isOpen: boolean;
  canDownload: boolean;
  onToggle: () => void;
}) {
  const [isLoading, setIsLoading] = useState(false);
  const [hasFailed, setHasFailed] = useState(false);

  async function download(format: FileFormat) {
    setIsLoading(true);
    setHasFailed(false);
    try {
      const file = await downloadDocument(
        document.id,
        format,
        loadAccessCode(),
      );
      saveFile(file, fileName(document.title ?? "", format));
    } catch {
      setHasFailed(true);
    } finally {
      setIsLoading(false);
    }
  }

  const linkStyle =
    "cursor-pointer underline underline-offset-4 hover:text-signal disabled:opacity-50";
  return (
    <>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-2 text-sm">
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={isOpen}
          className={linkStyle}
        >
          {isOpen ? "Close" : "Read"}
        </button>
        {(canDownload ? FILE_FORMATS : []).map(({ id, label }) => (
          <button
            key={id}
            type="button"
            onClick={() => download(id)}
            disabled={isLoading}
            aria-label={`Download as ${label}`}
            className={linkStyle}
          >
            {label}
          </button>
        ))}
      </div>
      {hasFailed && (
        <p role="alert" className="mt-2 text-sm text-bad">
          The download did not work. Please try again.
        </p>
      )}
    </>
  );
}

function saveFile(file: Blob, name: string) {
  const url = URL.createObjectURL(file);
  const link = window.document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  // Some browsers start the download a moment later.
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
