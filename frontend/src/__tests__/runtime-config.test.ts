import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import {
  getRuntimeConfig,
  getServerRuntimeConfig,
  serializeRuntimeConfig,
} from "@/lib/runtime-config";
import { getApiBaseUrl } from "@/lib/api";

describe("runtime-config (Core)", () => {
  const originalEnv = { ...process.env };

  beforeEach(() => {
    delete window.__ITERA_CONFIG__;
    process.env = { ...originalEnv };
    delete process.env.ITERA_API_URL;
    delete process.env.NEXT_PUBLIC_API_URL;
  });

  afterEach(() => {
    delete window.__ITERA_CONFIG__;
    process.env = originalEnv;
    vi.restoreAllMocks();
  });

  it("falls back to NEXT_PUBLIC_API_URL and default localhost:8000 when window.__ITERA_CONFIG__ is absent", () => {
    expect(getRuntimeConfig()).toMatchObject({
      apiUrl: "http://localhost:8000",
    });

    process.env.NEXT_PUBLIC_API_URL = "https://api.example.com";

    expect(getRuntimeConfig()).toMatchObject({
      apiUrl: "https://api.example.com",
    });
  });

  it("preserves explicit empty string apiUrl ('') on window.__ITERA_CONFIG__ for same-origin requests", () => {
    process.env.NEXT_PUBLIC_API_URL = "https://should-not-win.example.com";
    window.__ITERA_CONFIG__ = {
      apiUrl: "",
    };

    const cfg = getRuntimeConfig();
    expect(cfg.apiUrl).toBe("");
    expect(getApiBaseUrl()).toBe("");
  });

  it("falls back to NEXT_PUBLIC_API_URL when window.__ITERA_CONFIG__.apiUrl is undefined", () => {
    process.env.NEXT_PUBLIC_API_URL = "https://vercel-env.example.com";
    window.__ITERA_CONFIG__ = {};

    const cfg = getRuntimeConfig();
    expect(cfg.apiUrl).toBe("https://vercel-env.example.com");
  });

  it("getServerRuntimeConfig prioritizes ITERA_API_URL over NEXT_PUBLIC_API_URL and preserves empty ITERA_API_URL", () => {
    process.env.NEXT_PUBLIC_API_URL = "https://build-time.example.com";
    process.env.ITERA_API_URL = "";

    expect(getServerRuntimeConfig()).toMatchObject({
      apiUrl: "",
    });
  });

  it("serializeRuntimeConfig escapes '<' to prevent XSS", () => {
    const serialized = serializeRuntimeConfig({
      apiUrl: "</script><script>alert(1)</script>",
    });

    expect(serialized).not.toContain("</script>");
    expect(serialized).toContain("\\u003c/script>");
  });
});
