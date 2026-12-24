import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import McpAuthorizePage from "@/app/mcp/authorize/page";
import { api } from "@/lib/api";

let mockSearch = "consent_token=signed-tok-123";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(mockSearch),
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getMcpOAuthConsentInfo: vi.fn(),
      approveMcpOAuthConsent: vi.fn(),
      denyMcpOAuthConsent: vi.fn(),
    },
  };
});

describe("McpAuthorizePage", () => {
  const assignSpy = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    mockSearch = "consent_token=signed-tok-123";
    Object.defineProperty(window, "location", {
      value: { assign: assignSpy },
      writable: true,
    });
  });

  it("loads client consent info and redirects with code on Autorizza", async () => {
    vi.mocked(api.getMcpOAuthConsentInfo).mockResolvedValueOnce({
      client_id: "itera_cli_1",
      client_name: "ChatGPT",
      redirect_host: "chatgpt.com",
      scope: "read write",
      read_only_mode: false,
      mcp_enabled: true,
    });
    vi.mocked(api.approveMcpOAuthConsent).mockResolvedValueOnce({
      redirect_url: "https://chatgpt.com/cb?code=abc&state=st1",
    });

    render(<McpAuthorizePage />);

    expect(await screen.findByText("ChatGPT")).toBeInTheDocument();
    expect(screen.getByText("chatgpt.com")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /autorizza/i }));

    await waitFor(() => {
      expect(api.approveMcpOAuthConsent).toHaveBeenCalledWith(
        "signed-tok-123",
        "read write"
      );
      expect(assignSpy).toHaveBeenCalledWith(
        "https://chatgpt.com/cb?code=abc&state=st1"
      );
    });
  });

  it("redirects with access_denied on Nega", async () => {
    vi.mocked(api.getMcpOAuthConsentInfo).mockResolvedValueOnce({
      client_id: "itera_cli_1",
      client_name: "Claude Web",
      redirect_host: "claude.ai",
      scope: "read write",
      read_only_mode: true,
      mcp_enabled: true,
    });
    vi.mocked(api.denyMcpOAuthConsent).mockResolvedValueOnce({
      redirect_url: "https://claude.ai/cb?error=access_denied",
    });

    render(<McpAuthorizePage />);

    expect(await screen.findByText("Claude Web")).toBeInTheDocument();
    expect(screen.getByText(/sola lettura/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /nega/i }));

    await waitFor(() => {
      expect(api.denyMcpOAuthConsent).toHaveBeenCalledWith("signed-tok-123");
      expect(assignSpy).toHaveBeenCalledWith(
        "https://claude.ai/cb?error=access_denied"
      );
    });
  });
});
