import { describe, expect, it } from "vitest";
import { formatPhone, normalizeKz } from "./phone";

describe("normalizeKz", () => {
  it.each([
    ["87071234567", "+77071234567"],
    ["+7 707 123 45 67", "+77071234567"],
    ["7071234567", "+77071234567"],
    ["8 (747) 111-22-33", "+77471112233"],
  ])("normalizes %s", (raw, expected) => {
    expect(normalizeKz(raw)).toBe(expected);
  });

  it.each(["", "12345", "87271234567", "+1 202 555 12 34", "870712345678"])(
    "rejects %s",
    (raw) => {
      expect(normalizeKz(raw)).toBeNull();
    },
  );
});

describe("formatPhone", () => {
  it("formats E.164 for display", () => {
    expect(formatPhone("+77071234567")).toBe("+7 707 123 45 67");
  });
});
