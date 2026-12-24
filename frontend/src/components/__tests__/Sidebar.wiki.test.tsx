import React from "react";
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { AppShell } from "@/components/AppShell";
import { Providers } from "@/components/Providers";
import { Sidebar } from "@/components/Sidebar";

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
    back: vi.fn(),
    prefetch: vi.fn(),
  }),
  usePathname: () => "/wiki",
  useParams: () => ({}),
}));

vi.mock("@/lib/hooks", () => ({
  useAreas: () => ({ data: [] }),
  useTaskCounts: () => ({
    data: {
      inbox: 0,
      today: 0,
      overdue: 0,
      upcoming: 0,
      waiting_for: 0,
      someday_maybe: 0,
      geolocated_open: 0,
      pending_visits: 0,
    },
  }),
  useLeisureCounts: () => ({ data: null }),
  useHabitsToday: () => ({ data: null }),
  useCreateProject: () => ({ mutateAsync: vi.fn(), isPending: false }),
  useGoals: () => ({ data: [] }),
}));

vi.mock("@/components/QuickAddModal", () => ({
  QuickAddModal: () => null,
}));
vi.mock("@/components/AiChatSidebar", () => ({
  AiChatSidebar: () => null,
}));
vi.mock("@/components/VisitPromptHost", () => ({
  VisitPromptHost: () => null,
}));

describe("Sidebar Wiki section", () => {
  it("renders Wiki section strictly between Aree & Progetti and Life OS", () => {
    render(
      <Providers>
        <Sidebar mobileOpen={false} onCloseMobile={vi.fn()} />
      </Providers>
    );

    const areasHeading = screen.getByText("Aree & Progetti");
    const wikiHeading = screen.getByText("Wiki", { selector: "div" });
    const lifeOsHeading = screen.getByText("Life OS");

    expect(
      areasHeading.compareDocumentPosition(wikiHeading) &
        Node.DOCUMENT_POSITION_FOLLOWING
    ).toBeTruthy();
    expect(
      wikiHeading.compareDocumentPosition(lifeOsHeading) &
        Node.DOCUMENT_POSITION_FOLLOWING
    ).toBeTruthy();

    const wikiLink = screen.getByRole("link", { name: /^Wiki$/i });
    expect(wikiLink).toHaveAttribute("href", "/wiki");
    expect(wikiLink.className).toContain("font-semibold");

    const dailyLink = screen.getByRole("link", {
      name: /Apri Daily Note di oggi/i,
    });
    expect(dailyLink).toHaveAttribute("href", "/wiki?daily=today");
  });

  it("AppShell main applies full-bleed wiki-wide classes", () => {
    render(
      <Providers>
        <AppShell>
          <div data-wiki-wide="true">Wiki</div>
        </AppShell>
      </Providers>
    );

    const mainEl = screen.getByRole("main");
    expect(mainEl).toHaveClass(
      "has-[[data-wiki-wide=true]]:max-w-none",
      "has-[[data-wiki-wide=true]]:p-0",
      "has-[[data-wiki-wide=true]]:h-full",
      "has-[[data-wiki-wide=true]]:overflow-hidden"
    );
  });
});
