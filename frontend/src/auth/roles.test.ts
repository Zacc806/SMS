import { describe, expect, it } from "vitest";
import { can } from "./roles";

describe("can", () => {
  it("admin can do everything", () => {
    expect(can("admin", "manageSettings")).toBe(true);
    expect(can("admin", "manageCampaigns")).toBe(true);
    expect(can("admin", "editTemplates")).toBe(true);
  });

  it("operator manages campaigns but not settings", () => {
    expect(can("operator", "manageCampaigns")).toBe(true);
    expect(can("operator", "manageStopList")).toBe(true);
    expect(can("operator", "manageSettings")).toBe(false);
    expect(can("operator", "editTemplates")).toBe(false);
  });

  it("viewer can do nothing mutating", () => {
    expect(can("viewer", "manageCampaigns")).toBe(false);
    expect(can("viewer", "manageStopList")).toBe(false);
    expect(can("viewer", "manageSettings")).toBe(false);
  });
});
