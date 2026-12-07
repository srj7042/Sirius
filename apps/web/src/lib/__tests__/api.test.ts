import { afterEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "@/lib/api";

describe("apiFetch", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("attaches X-CSRF-Token on state-changing requests when sirius_csrf cookie is present", async () => {
    vi.stubGlobal("document", { cookie: "sirius_csrf=csrf-token-123" });
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), { status: 200, headers: { "Content-Type": "application/json" } })
    );
    vi.stubGlobal("fetch", fetchMock);

    const res = await apiFetch<{ ok: boolean }>("/news/123/save", { method: "POST" });
    expect(res).toEqual({ ok: true });

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/proxy/news/123/save");
    expect((init.headers as Headers).get("X-CSRF-Token")).toBe("csrf-token-123");
  });

  it("throws backend detail message when response is not ok", async () => {
    vi.stubGlobal("document", { cookie: "" });
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Admin role required" }), {
          status: 403,
          headers: { "Content-Type": "application/json" },
        })
      )
    );

    await expect(apiFetch("/news/ingest", { method: "POST" })).rejects.toThrow("Admin role required");
  });

  it("returns undefined on 204 No Content", async () => {
    vi.stubGlobal("document", { cookie: "" });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })));

    const res = await apiFetch("/news/123/save", { method: "DELETE" });
    expect(res).toBeUndefined();
  });
});
