// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Overview } from "../../api/types";

vi.mock("../../api/resources", () => ({
  overviewApi: { get: vi.fn() },
  settingsApi: { resumeSending: vi.fn() },
}));
vi.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ allowed: () => true }) }));

import { overviewApi } from "../../api/resources";
import { ToastProvider } from "../../components/ui";
import { DashboardPage } from "./DashboardPage";

function sample(overrides: Partial<Overview> = {}): Overview {
  return {
    campaigns: [
      {
        id: 1,
        name: "ЖК Атмосфера",
        status: "active",
        total: 263,
        delivered: 162,
        undelivered: 6,
        failed: 79,
        pending: 16,
        cancelled: 0,
        delivered_pct: 61.6,
        stages: [
          { stage_no: 1, status: "done", total: 263, delivered: 162, undelivered: 6, failed: 79, pending: 16 },
          { stage_no: 2, status: "pending", total: 0, delivered: 0, undelivered: 0, failed: 0, pending: 0 },
        ],
      },
    ],
    dry_run: false,
    sending_halted: null,
    sender_name: "",
    send_rate_per_minute: 30,
    quiet_start: "09:00",
    quiet_end: "20:00",
    balance: "30095.0000",
    balance_currency: "KZT",
    worker_ok: true,
    worker_heartbeat_age_seconds: 2,
    ...overrides,
  };
}

function renderDashboard() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <DashboardPage />
      </ToastProvider>
    </MemoryRouter>,
  );
}

describe("DashboardPage", () => {
  afterEach(() => vi.clearAllMocks());

  it("renders KPI totals, live mode and campaign progress", async () => {
    vi.mocked(overviewApi.get).mockResolvedValue(sample());
    renderDashboard();
    expect(await screen.findByText("162")).toBeDefined();
    expect(screen.getByText("БОЕВОЙ РЕЖИМ")).toBeDefined();
    expect(screen.getByText("ЖК Атмосфера")).toBeDefined();
    expect(screen.getByText("61.6%")).toBeDefined();
    expect(screen.getByText(/30095\.0000 KZT/)).toBeDefined();
    expect(screen.getByText("этап 1")).toBeDefined();
  });

  it("shows test-mode chip and a sending-halted banner", async () => {
    vi.mocked(overviewApi.get).mockResolvedValue(
      sample({ dry_run: true, sending_halted: { reason: "нет баланса", at: "x" } }),
    );
    renderDashboard();
    expect(await screen.findByText("ТЕСТОВЫЙ РЕЖИМ")).toBeDefined();
    expect(screen.getByText(/нет баланса/)).toBeDefined();
  });
});
