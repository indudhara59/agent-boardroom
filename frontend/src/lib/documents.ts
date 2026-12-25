import type { Source } from "./tasks";

export type DocumentKind = "minutes" | "report" | "proposal";

export type WrittenDocument = {
  id: number;
  kind: DocumentKind;
  status: "writing" | "done" | "failed";
  title: string | null;
  details: string[];
  content: string | null;
  sources: Source[];
};

export const DOCUMENT_KINDS: { id: DocumentKind; label: string }[] = [
  { id: "minutes", label: "Meeting minutes" },
  { id: "report", label: "Report" },
  { id: "proposal", label: "Proposal" },
];

export const FILE_FORMATS = [
  { id: "docx", label: "Word" },
  { id: "pdf", label: "PDF" },
  { id: "md", label: "Markdown" },
] as const;

export type FileFormat = (typeof FILE_FORMATS)[number]["id"];

export function kindLabel(kind: DocumentKind): string {
  return DOCUMENT_KINDS.find(({ id }) => id === kind)?.label ?? kind;
}

/** Keeps letters of any language, and drops what file systems do not accept. */
export function fileName(title: string, format: FileFormat): string {
  const name = title
    .replace(/[^\p{L}\p{M}\p{N}._ -]+/gu, " ")
    .replace(/\s+/g, " ")
    .replace(/^[. ]+|[. ]+$/g, "")
    .slice(0, 80)
    .trim();
  return `${name || "Document"}.${format}`;
}
