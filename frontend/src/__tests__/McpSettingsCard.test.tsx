import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { McpSettingsCard } from "@/components/McpSettingsCard";
import { Providers } from "@/components/Providers";
import { api } from "@/lib/api";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getMcpSettings: vi.fn(),
      updateMcpSettings: vi.fn(),
      createMcpToken: vi.fn(),
      revokeMcpToken: vi.fn(),
      revokeMcpClient: vi.fn(),
    },
  };
});

function renderCard() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <Providers>
        <McpSettingsCard />
      </Providers>
    </QueryClientProvider>
  );
}

describe("McpSettingsCard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getMcpSettings).mockResolvedValue({
      mcp_url: "https://itera.example.com/mcp",
      enabled: true,
      read_only: false,
      personal_tokens: [
        {
          id: "tok-1",
          name: "Gemini CLI",
          token_prefix: "itera_pat_abcd",
          token_type: "pat",
          scope: "read write",
          client_id: null,
          last_used_at: null,
          expires_at: null,
          created_at: "2026-12-16T10:00:00Z",
        },
      ],
      oauth_clients: [
        {
          client_id: "itera_cli_123",
          client_name: "Claude Web",
          redirect_uris: ["https://claude.ai/api/mcp/auth_callback"],
          active_tokens_count: 2,
          last_used_at: "2026-12-16T11:00:00Z",
          created_at: "2026-12-16T09:00:00Z",
        },
      ],
    });
  });

  it("displays MCP URL, toggles read_only, creates PAT once, and revokes tokens/clients", async () => {
    vi.mocked(api.updateMcpSettings).mockResolvedValueOnce({
      mcp_url: "https://itera.example.com/mcp",
      enabled: true,
      read_only: true,
      personal_tokens: [],
      oauth_clients: [],
    });
    vi.mocked(api.createMcpToken).mockResolvedValueOnce({
      token: "itera_pat_supersecret123",
      item: {
        id: "tok-2",
        name: "Claude Desktop",
        token_prefix: "itera_pat_supe",
        token_type: "pat",
        scope: "read",
        client_id: null,
        last_used_at: null,
        expires_at: null,
        created_at: "2026-12-16T12:00:00Z",
      },
    });
    vi.mocked(api.revokeMcpToken).mockResolvedValueOnce(undefined);
    vi.mocked(api.revokeMcpClient).mockResolvedValueOnce(undefined);

    renderCard();

    const urlInput = (await screen.findByLabelText(
      "URL endpoint MCP"
    )) as HTMLInputElement;
    expect(urlInput.value).toBe("https://itera.example.com/mcp");
    expect(screen.getByText("Claude Web")).toBeInTheDocument();
    expect(screen.getByText("Gemini CLI")).toBeInTheDocument();

    // Revoke OAuth client
    fireEvent.click(screen.getByRole("button", { name: /revoca accesso/i }));
    await waitFor(() => {
      expect(api.revokeMcpClient).toHaveBeenCalledWith("itera_cli_123");
    });

    // Revoke PAT
    fireEvent.click(screen.getByRole("button", { name: /^revoca$/i }));
    await waitFor(() => {
      expect(api.revokeMcpToken).toHaveBeenCalledWith("tok-1");
    });

    // Toggle read_only
    const roCheckbox = screen.getByLabelText("Modalità sola lettura MCP");
    fireEvent.click(roCheckbox);
    await waitFor(() => {
      expect(api.updateMcpSettings).toHaveBeenCalledWith({ read_only: true });
    });

    // Create new PAT
    fireEvent.change(screen.getByLabelText("Nome nuovo token MCP"), {
      target: { value: "Claude Desktop" },
    });
    fireEvent.change(screen.getByLabelText("Permessi token MCP"), {
      target: { value: "read" },
    });
    fireEvent.click(screen.getByRole("button", { name: /genera token/i }));

    expect(
      await screen.findByText("itera_pat_supersecret123")
    ).toBeInTheDocument();
    expect(api.createMcpToken).toHaveBeenCalledWith({
      name: "Claude Desktop",
      scope: "read",
    });
  });
});
