import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { AppShell } from "@/components/AppShell";
import { Sidebar } from "@/components/Sidebar";
import { Providers } from "@/components/Providers";

const mockTaskCounts = vi.fn(() => ({
  inbox: 2,
  today: 3,
  overdue: 1,
  upcoming: 4,
  waiting_for: 0,
  someday_maybe: 0,
  geolocated_open: 5,
  pending_visits: 0,
}));

const mockLeisureCounts = vi.fn(() => ({
  to_consume: 0,
  in_progress: 0,
  paused: 0,
  completed: 0,
  dropped: 0,
  active_total: 0,
  history_total: 0,
  by_category: {
    book: 0,
    movie: 0,
    series: 0,
    video: 0,
    course: 0,
    podcast: 0,
    game: 0,
  },
  completed_by_category: {
    book: 0,
    movie: 0,
    series: 0,
    video: 0,
    course: 0,
    podcast: 0,
    game: 0,
  },
}));

const mockHabitsToday = vi.fn(() => ({
  date: "2026-12-19",
  due_today_count: 0,
  completed_today_count: 0,
  at_risk_streak_count: 0,
  habits: [],
}));

vi.mock("@/lib/hooks", () => ({
  useAreas: () => ({ data: [] }),
  useTaskCounts: () => ({
    data: mockTaskCounts(),
  }),
  useLeisureCounts: () => ({
    data: mockLeisureCounts(),
  }),
  useHabitsToday: () => ({
    data: mockHabitsToday(),
  }),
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

describe("SidebarLayout", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("AppShell uses fixed viewport classes on desktop and scrollable main column", () => {
    const { container } = render(
      <Providers>
        <AppShell>
          <div data-testid="page-content">Contenuto</div>
        </AppShell>
      </Providers>
    );

    const outerShell = container.firstElementChild as HTMLElement;
    expect(outerShell).toHaveClass("lg:h-screen", "lg:overflow-hidden");

    const mainEl = screen.getByRole("main");
    expect(mainEl).toHaveClass(
      "max-w-4xl",
      "has-[[data-calendar-wide=true]]:max-w-none"
    );
    const contentColumn = mainEl.parentElement as HTMLElement;
    expect(contentColumn).toHaveClass("lg:overflow-y-auto");

    const mobileHeader = contentColumn.querySelector("header");
    expect(mobileHeader).toHaveClass("lg:hidden");
  });

  it("Sidebar desktop aside has lg:h-screen and scrollable nav has sidebar-scrollbar", () => {
    const { container } = render(
      <Providers>
        <Sidebar mobileOpen={false} onCloseMobile={vi.fn()} />
      </Providers>
    );

    const desktopAside = container.querySelector("aside");
    expect(desktopAside).not.toBeNull();
    expect(desktopAside).toHaveClass("lg:h-screen", "lg:block");

    const nav = screen.getByRole("navigation", { name: "Viste GTD" });
    const scrollableNavContainer = nav.parentElement as HTMLElement;
    expect(scrollableNavContainer).toHaveClass(
      "overflow-y-auto",
      "sidebar-scrollbar"
    );

    const logoImgs = screen.getAllByAltText("Itera");
    expect(logoImgs.length).toBeGreaterThan(0);
    expect(logoImgs[0]).toHaveAttribute("src", "/itera-icon.png");
    expect(screen.getAllByText("Itera").length).toBeGreaterThan(0);
  });

  it("Sidebar mobile drawer behavior remains intact with lg:hidden", () => {
    const onCloseMobile = vi.fn();
    const { container } = render(
      <Providers>
        <Sidebar mobileOpen={true} onCloseMobile={onCloseMobile} />
      </Providers>
    );

    const mobileOverlay = container.querySelector(".fixed.inset-0");
    expect(mobileOverlay).not.toBeNull();
    expect(mobileOverlay).toHaveClass("lg:hidden");

    fireEvent.click(mobileOverlay!);
    expect(onCloseMobile).toHaveBeenCalledTimes(1);
  });

  it("renders Mappa nav item with geolocated_open count and pulsing pending_visits badge", () => {
    mockTaskCounts.mockReturnValueOnce({
      inbox: 2,
      today: 3,
      overdue: 1,
      upcoming: 4,
      waiting_for: 0,
      someday_maybe: 0,
      geolocated_open: 7,
      pending_visits: 0,
    });

    const { rerender } = render(
      <Providers>
        <Sidebar mobileOpen={false} onCloseMobile={vi.fn()} />
      </Providers>
    );

    const mapLink = screen.getByRole("link", { name: /mappa/i });
    expect(mapLink).toHaveAttribute("href", "/map");
    expect(mapLink).toHaveTextContent("7");
    expect(screen.queryByTitle("Visite da confermare")).not.toBeInTheDocument();

    mockTaskCounts.mockReturnValueOnce({
      inbox: 2,
      today: 3,
      overdue: 1,
      upcoming: 4,
      waiting_for: 0,
      someday_maybe: 0,
      geolocated_open: 7,
      pending_visits: 3,
    });

    rerender(
      <Providers>
        <Sidebar mobileOpen={false} onCloseMobile={vi.fn()} />
      </Providers>
    );

    const pendingBadge = screen.getByTitle("Visite da confermare");
    expect(pendingBadge).toHaveTextContent("3");
    expect(pendingBadge).toHaveClass("animate-pulse");
  });

  it("renders Tempo libero link in Life OS with in_progress badge when > 0", () => {
    mockLeisureCounts.mockReturnValueOnce({
      to_consume: 4,
      in_progress: 2,
      paused: 0,
      completed: 5,
      dropped: 0,
      active_total: 6,
      history_total: 5,
      by_category: {
        book: 2,
        movie: 1,
        series: 1,
        video: 0,
        course: 1,
        podcast: 1,
        game: 0,
      },
      completed_by_category: {
        book: 2,
        movie: 2,
        series: 1,
        video: 0,
        course: 0,
        podcast: 0,
        game: 0,
      },
    });

    render(
      <Providers>
        <Sidebar mobileOpen={false} onCloseMobile={vi.fn()} />
      </Providers>
    );

    const leisureLink = screen.getByRole("link", { name: /tempo libero/i });
    expect(leisureLink).toHaveAttribute("href", "/leisure");
    expect(leisureLink).toHaveTextContent("2");
  });

  it("renders Abitudini link in Life OS with compact completion badge", () => {
    mockHabitsToday.mockReturnValueOnce({
      date: "2026-12-19",
      due_today_count: 4,
      completed_today_count: 2,
      at_risk_streak_count: 1,
      habits: [],
    });

    const { rerender } = render(
      <Providers>
        <Sidebar mobileOpen={false} onCloseMobile={vi.fn()} />
      </Providers>
    );

    const habitsLink = screen.getByRole("link", { name: /abitudini/i });
    expect(habitsLink).toHaveAttribute("href", "/habits");
    const badge = screen.getByTitle("Abitudini completate oggi");
    expect(badge).toHaveTextContent("2/4");
    expect(badge).toHaveClass("bg-amber-100");

    mockHabitsToday.mockReturnValueOnce({
      date: "2026-12-19",
      due_today_count: 4,
      completed_today_count: 4,
      at_risk_streak_count: 0,
      habits: [],
    });

    rerender(
      <Providers>
        <Sidebar mobileOpen={false} onCloseMobile={vi.fn()} />
      </Providers>
    );

    const doneBadge = screen.getByTitle("Abitudini completate oggi");
    expect(doneBadge).toHaveTextContent("4/4");
    expect(doneBadge).toHaveClass("bg-emerald-100");
  });
});
