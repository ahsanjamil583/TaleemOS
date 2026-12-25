import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiHttpError, apiRequest } from "./api";

describe("apiRequest and CSRF handling", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.cookie = "taleemos_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
  });

  it("omits X-CSRF-Token on GET requests and includes credentials", async () => {
    document.cookie = "taleemos_csrf=csrf-token-123; path=/";
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );

    const res = await apiRequest<{ ok: boolean }>("/health/live");
    expect(res.ok).toBe(true);
    const [, init] = fetchSpy.mock.calls[0];
    expect(init?.credentials).toBe("include");
    expect((init?.headers as Record<string, string>)["X-CSRF-Token"]).toBeUndefined();
  });

  it("attaches X-CSRF-Token on mutating POST requests", async () => {
    document.cookie = "taleemos_csrf=csrf-token-xyz; path=/";
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ created: true }), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      })
    );

    await apiRequest("/sessions", { method: "POST", body: JSON.stringify({ a: 1 }) });
    const [, init] = fetchSpy.mock.calls[0];
    expect((init?.headers as Record<string, string>)["X-CSRF-Token"]).toBe("csrf-token-xyz");
  });

  it("returns undefined on 204 No Content", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(new Response(null, { status: 204 }));
    const result = await apiRequest<void>("/sessions/current", { method: "DELETE" });
    expect(result).toBeUndefined();
  });

  it("throws ApiHttpError with status and currentVersion on 409 conflict", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({ detail: "Register changed", current_version: 4 }),
        { status: 409, headers: { "Content-Type": "application/json" } }
      )
    );

    await expect(apiRequest("/attendance/submit", { method: "POST", body: "{}" })).rejects.toMatchObject({
      name: "ApiHttpError",
      message: "Register changed",
      status: 409,
      currentVersion: 4,
    });
    expect(new ApiHttpError("x", 409, 4)).toBeInstanceOf(Error);
  });
});
