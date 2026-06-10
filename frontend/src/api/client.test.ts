import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, setUnauthorizedHandler } from "./client";

function mockFetch(status: number, body: unknown): void {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(body === undefined ? null : JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      }),
    ),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  setUnauthorizedHandler(() => undefined);
});

describe("api", () => {
  it("returns parsed json on success", async () => {
    mockFetch(200, { id: 1 });
    await expect(api<{ id: number }>("/v1/x")).resolves.toEqual({ id: 1 });
  });

  it("throws ApiError with detail on failure", async () => {
    mockFetch(409, { detail: "Конфликт" });
    const error = await api("/v1/x").catch((err: unknown) => err);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 409, message: "Конфликт" });
  });

  it("fires unauthorized handler exactly once on 401", async () => {
    mockFetch(401, { detail: "x" });
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    await expect(api("/v1/x")).rejects.toMatchObject({ status: 401 });
    expect(handler).toHaveBeenCalledTimes(1);
  });

  it("sends json body with content-type", async () => {
    mockFetch(200, {});
    await api("/v1/x", { method: "POST", json: { a: 1 } });
    const fetchMock = vi.mocked(fetch);
    const [, init] = fetchMock.mock.calls[0]!;
    expect(init?.body).toBe(JSON.stringify({ a: 1 }));
    expect((init?.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
  });
});
