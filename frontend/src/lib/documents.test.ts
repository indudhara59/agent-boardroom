import { expect, test } from "vitest";
import { fileName } from "./documents";

test("file names keep letters and lose special characters", () => {
  expect(fileName("Proposal: Parkplätze / Größe?", "docx")).toBe(
    "Proposal Parkplätze Größe.docx",
  );
  expect(fileName("../..", "pdf")).toBe("Document.pdf");
  expect(fileName("x".repeat(200), "md")).toHaveLength(83);
});
