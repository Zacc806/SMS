// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { UploadReport } from "../../api/types";
import { ValidationReport } from "./ValidationReport";

function report(overrides: Partial<UploadReport> = {}): UploadReport {
  return {
    upload_id: 1,
    filename: "list.xlsx",
    total_rows: 10,
    valid: 8,
    invalid: 1,
    duplicates: 1,
    stoplisted: 0,
    new_vs_previous_stage: 0,
    applied: false,
    errors: [
      {
        row: 3,
        raw_phone: "12345",
        raw_object: "ЖК А",
        code: "invalid_phone",
        message: "Не удалось распознать номер",
      },
    ],
    ...overrides,
  };
}

describe("ValidationReport", () => {
  it("renders summary numerals and error rows", () => {
    render(<ValidationReport report={report()} />);
    expect(screen.getByText("10")).toBeDefined();
    expect(screen.getByText("всего строк")).toBeDefined();
    expect(screen.getByText("12345")).toBeDefined();
    expect(screen.getByText("не распознан номер")).toBeDefined();
  });

  it("caps shown errors at 200 and reports the rest", () => {
    const errors = Array.from({ length: 250 }, (_, index) => ({
      row: index + 1,
      raw_phone: String(index),
      raw_object: "",
      code: "invalid_phone" as const,
      message: "x",
    }));
    render(<ValidationReport report={report({ errors, invalid: 250 })} />);
    expect(screen.getByText(/и ещё 50/)).toBeDefined();
  });

  it("shows new-vs-previous-stage anomaly counter when present", () => {
    render(<ValidationReport report={report({ new_vs_previous_stage: 3 })} />);
    expect(screen.getByText("новых vs пред. этап")).toBeDefined();
  });
});
