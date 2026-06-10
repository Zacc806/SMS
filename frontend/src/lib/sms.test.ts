import { describe, expect, it } from "vitest";
import { renderTemplate, smsSegments } from "./sms";

describe("smsSegments", () => {
  it("counts UCS-2 boundaries 70/67", () => {
    expect(smsSegments("я".repeat(70)).segments).toBe(1);
    expect(smsSegments("я".repeat(71)).segments).toBe(2);
    expect(smsSegments("я".repeat(134)).segments).toBe(2);
    expect(smsSegments("я".repeat(135)).segments).toBe(3);
  });

  it("counts GSM-7 boundaries 160/153", () => {
    expect(smsSegments("a".repeat(160))).toEqual({ encoding: "GSM-7", chars: 160, segments: 1 });
    expect(smsSegments("a".repeat(161)).segments).toBe(2);
  });

  it("extension chars cost two septets", () => {
    expect(smsSegments("{".repeat(80)).chars).toBe(160);
  });

  it("empty text has zero segments", () => {
    expect(smsSegments("").segments).toBe(0);
  });
});

describe("renderTemplate", () => {
  it("substitutes 10th of next month", () => {
    const june = new Date(2026, 5, 15);
    expect(renderTemplate("до {дата}", june)).toBe("до 10.07.2026");
  });

  it("rolls December to January", () => {
    const december = new Date(2026, 11, 31);
    expect(renderTemplate("до {дата}", december)).toBe("до 10.01.2027");
  });
});
