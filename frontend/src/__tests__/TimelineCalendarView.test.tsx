import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, createEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { TimelineCalendarView } from "@/components/TimelineCalendarView";
import { api } from "@/lib/api";
import { getTodayISO } from "@/lib/date";
import type { CalendarEventsOut, TaskOut } from "@/lib/types";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    api: {
      ...actual.api,
      getCalendarEvents: vi.fn(),
      updateTask: vi.fn(),
    },
  };
});

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

function makeTask(overrides: Partial<TaskOut> = {}): TaskOut {
  return {
    id: "t-1",
    title: "Task di test",
    description: null,
    status: "active",
    priority: 2,
    due_date: getTodayISO(),
    due_time: null,
    estimated_minutes: 30,
    area_id: null,
    project_id: null,
    goal_id: null,
    area_name: null,
    project_name: null,
    postpone_count: 0,
    completed_at: null,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    ...overrides,
  };
}

function createDataTransfer() {
  const data: Record<string, string> = {};
  return {
    data,
    effectAllowed: "move",
    dropEffect: "move",
    setData(k: string, v: string) {
      data[k] = v;
    },
    getData(k: string) {
      return data[k] || "";
    },
  };
}

describe("TimelineCalendarView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    const emptyEvents: CalendarEventsOut = {
      connected: true,
      last_synced_at: null,
      events: [],
      free_slots: [],
    };
    vi.mocked(api.getCalendarEvents).mockResolvedValue(emptyEvents);
  });

  it("renders 24-hour labels from 00:00 to 23:00 and 1 day column in today mode", async () => {
    renderWithQuery(
      <TimelineCalendarView
        mode="today"
        tasks={[]}
        onSelectTask={vi.fn()}
        onRescheduleTask={vi.fn()}
      />
    );

    expect(screen.getByText("00:00")).toBeInTheDocument();
    expect(screen.getByText("08:00")).toBeInTheDocument();
    expect(screen.getByText("12:00")).toBeInTheDocument();
    expect(screen.getByText("23:00")).toBeInTheDocument();

    const dayColumns = screen.getAllByTestId(/^calendar-day-column-/);
    expect(dayColumns).toHaveLength(1);
    expect(dayColumns[0]).toHaveAttribute(
      "data-testid",
      `calendar-day-column-${getTodayISO()}`
    );
  });

  it("renders 7 Mon-Sun day columns in upcoming mode regardless of today's day of week, with week navigation and data-calendar-wide", () => {
    vi.useFakeTimers();
    try {
      // Wednesday 2026-12-09 -> week is Mon 2026-12-07 to Sun 2026-12-13
      vi.setSystemTime(new Date(2026, 11, 9, 10, 0, 0));

      renderWithQuery(
        <TimelineCalendarView
          mode="upcoming"
          tasks={[]}
          onSelectTask={vi.fn()}
          onRescheduleTask={vi.fn()}
        />
      );

      const root = screen.getByTestId("timeline-calendar-view");
      expect(root).toHaveAttribute("data-calendar-wide", "true");

      let dayColumns = screen.getAllByTestId(/^calendar-day-column-/);
      expect(dayColumns).toHaveLength(7);
      expect(dayColumns[0]).toHaveAttribute(
        "data-testid",
        "calendar-day-column-2026-12-07"
      );
      expect(dayColumns[6]).toHaveAttribute(
        "data-testid",
        "calendar-day-column-2026-12-13"
      );
      expect(api.getCalendarEvents).toHaveBeenCalledWith(
        "2026-12-07",
        "2026-12-13"
      );

      // Navigate to next week
      fireEvent.click(screen.getByRole("button", { name: /settimana succ/i }));
      dayColumns = screen.getAllByTestId(/^calendar-day-column-/);
      expect(dayColumns[0]).toHaveAttribute(
        "data-testid",
        "calendar-day-column-2026-12-14"
      );
      expect(dayColumns[6]).toHaveAttribute(
        "data-testid",
        "calendar-day-column-2026-12-20"
      );
      expect(api.getCalendarEvents).toHaveBeenCalledWith(
        "2026-12-14",
        "2026-12-20"
      );

      // Navigate back to current week
      fireEvent.click(
        screen.getByRole("button", { name: /questa settimana/i })
      );
      dayColumns = screen.getAllByTestId(/^calendar-day-column-/);
      expect(dayColumns[0]).toHaveAttribute(
        "data-testid",
        "calendar-day-column-2026-12-07"
      );

      // Navigate to previous week
      fireEvent.click(screen.getByRole("button", { name: /settimana prec/i }));
      dayColumns = screen.getAllByTestId(/^calendar-day-column-/);
      expect(dayColumns[0]).toHaveAttribute(
        "data-testid",
        "calendar-day-column-2026-11-30"
      );
      expect(dayColumns[6]).toHaveAttribute(
        "data-testid",
        "calendar-day-column-2026-12-06"
      );
      expect(api.getCalendarEvents).toHaveBeenCalledWith(
        "2026-11-30",
        "2026-12-06"
      );
    } finally {
      vi.useRealTimers();
    }
  });

  it("renders read-only meeting cards (timed and all-day) from Google Calendar", async () => {
    const today = getTodayISO();
    vi.mocked(api.getCalendarEvents).mockResolvedValue({
      connected: true,
      last_synced_at: null,
      events: [
        {
          id: "ev-all-day",
          external_event_id: "g-1",
          calendar_id: "primary",
          title: "Ferie aziendali",
          start_at: `${today}T00:00:00`,
          end_at: `${today}T23:59:59`,
          is_all_day: true,
          location: null,
          status: "confirmed",
        },
        {
          id: "ev-timed",
          external_event_id: "g-2",
          calendar_id: "primary",
          title: "Standup mattutino",
          start_at: `${today}T09:00:00`,
          end_at: `${today}T10:00:00`,
          is_all_day: false,
          location: "Meet",
          status: "confirmed",
        },
      ],
      free_slots: [],
    });

    renderWithQuery(
      <TimelineCalendarView
        mode="today"
        tasks={[]}
        onSelectTask={vi.fn()}
        onRescheduleTask={vi.fn()}
      />
    );

    expect(await screen.findByText("Ferie aziendali")).toBeInTheDocument();
    const timedMeeting = await screen.findByText("Standup mattutino");
    const meetingCard = timedMeeting.closest("[data-testid='calendar-event-ev-timed']");
    expect(meetingCard).not.toBeNull();
    expect(meetingCard).toHaveAttribute("draggable", "false");
  });

  it("renders timed tasks with height proportional to estimated_minutes or 30-min default, and calls onSelectTask on click", () => {
    const today = getTodayISO();
    const onSelectTask = vi.fn();
    const task60 = makeTask({
      id: "t-60",
      title: "Deep work",
      due_date: today,
      due_time: "10:00:00",
      estimated_minutes: 60,
    });
    const taskNull = makeTask({
      id: "t-null",
      title: "Quick check",
      due_date: today,
      due_time: "14:00:00",
      estimated_minutes: null,
    });

    renderWithQuery(
      <TimelineCalendarView
        mode="today"
        tasks={[task60, taskNull]}
        onSelectTask={onSelectTask}
        onRescheduleTask={vi.fn()}
      />
    );

    const card60 = screen.getByTestId("calendar-task-t-60");
    const cardNull = screen.getByTestId("calendar-task-t-null");

    expect(card60).toHaveAttribute("draggable", "true");
    expect(card60).toHaveStyle({ height: "96px" });
    expect(cardNull).toHaveStyle({ height: "48px" });

    fireEvent.click(card60);
    expect(onSelectTask).toHaveBeenCalledWith(task60);
  });

  it("enforces 24px minimum height for 15-min or shorter slots and avoids overlap for consecutive 15-min items", () => {
    const today = getTodayISO();
    const t0930 = makeTask({
      id: "t-0930",
      title: "Slot 09:30",
      due_date: today,
      due_time: "09:30:00",
      estimated_minutes: 15,
    });
    const t0945 = makeTask({
      id: "t-0945",
      title: "Slot 09:45",
      due_date: today,
      due_time: "09:45:00",
      estimated_minutes: 15,
    });
    const t1000 = makeTask({
      id: "t-1000",
      title: "Slot 10:00",
      due_date: today,
      due_time: "10:00:00",
      estimated_minutes: 5,
    });
    const t1100 = makeTask({
      id: "t-1100",
      title: "Short 5m",
      due_date: today,
      due_time: "11:00:00",
      estimated_minutes: 5,
    });
    const t1110 = makeTask({
      id: "t-1110",
      title: "Overlap at 11:10",
      due_date: today,
      due_time: "11:10:00",
      estimated_minutes: 15,
    });

    renderWithQuery(
      <TimelineCalendarView
        mode="today"
        tasks={[t0930, t0945, t1000, t1100, t1110]}
        onSelectTask={vi.fn()}
        onRescheduleTask={vi.fn()}
      />
    );

    const card0930 = screen.getByTestId("calendar-task-t-0930");
    const card0945 = screen.getByTestId("calendar-task-t-0945");
    const card1000 = screen.getByTestId("calendar-task-t-1000");
    expect(card0930).toHaveStyle({ top: "912px", height: "24px", width: "100%" });
    expect(card0945).toHaveStyle({ top: "936px", height: "24px", width: "100%" });
    expect(card1000).toHaveStyle({ top: "960px", height: "24px", width: "100%" });

    // 5-min task at 11:00 reserves 15 min so 11:10 is placed side-by-side
    const card1100 = screen.getByTestId("calendar-task-t-1100");
    const card1110 = screen.getByTestId("calendar-task-t-1110");
    expect(card1100).toHaveStyle({ width: "50%" });
    expect(card1110).toHaveStyle({ width: "50%" });
  });

  it("positions overlapping meetings and tasks side-by-side", async () => {
    const today = getTodayISO();
    vi.mocked(api.getCalendarEvents).mockResolvedValue({
      connected: true,
      last_synced_at: null,
      events: [
        {
          id: "ev-overlap",
          external_event_id: "g-ov",
          calendar_id: "primary",
          title: "Riunione overlap",
          start_at: `${today}T11:00:00`,
          end_at: `${today}T12:00:00`,
          is_all_day: false,
          location: null,
          status: "confirmed",
        },
      ],
      free_slots: [],
    });

    const overlappingTask = makeTask({
      id: "t-overlap",
      title: "Task overlap",
      due_date: today,
      due_time: "11:30:00",
      estimated_minutes: 60,
    });

    renderWithQuery(
      <TimelineCalendarView
        mode="today"
        tasks={[overlappingTask]}
        onSelectTask={vi.fn()}
        onRescheduleTask={vi.fn()}
      />
    );

    const meetingCard = await screen.findByTestId("calendar-event-ev-overlap");
    const taskCard = screen.getByTestId("calendar-task-t-overlap");

    expect(meetingCard).toHaveStyle({ width: "50%" });
    expect(taskCard).toHaveStyle({ width: "50%" });
  });

  it("renders tasks without due_time in the 'Da pianificare' tray", () => {
    const today = getTodayISO();
    const unscheduledTask = makeTask({
      id: "t-unscheduled",
      title: "Senza orario",
      due_date: today,
      due_time: null,
    });
    const scheduledTask = makeTask({
      id: "t-scheduled",
      title: "Con orario",
      due_date: today,
      due_time: "15:00:00",
    });

    renderWithQuery(
      <TimelineCalendarView
        mode="today"
        tasks={[unscheduledTask, scheduledTask]}
        onSelectTask={vi.fn()}
        onRescheduleTask={vi.fn()}
      />
    );

    const tray = screen.getByTestId("unscheduled-tray");
    expect(tray).toHaveTextContent("Da pianificare");
    expect(tray).toHaveTextContent("Senza orario");
    expect(tray).not.toHaveTextContent("Con orario");
  });

  it("supports HTML5 DnD from 'Da pianificare' onto a day column with 15-min snapping, and dropping back onto tray clears due_time", () => {
    const today = getTodayISO();
    const onRescheduleTask = vi.fn();
    const unscheduledTask = makeTask({
      id: "t-drag",
      title: "Trascinami",
      due_date: today,
      due_time: null,
    });
    const scheduledTask = makeTask({
      id: "t-sched",
      title: "Già pianificato",
      due_date: today,
      due_time: "10:00:00",
    });

    renderWithQuery(
      <TimelineCalendarView
        mode="today"
        tasks={[unscheduledTask, scheduledTask]}
        onSelectTask={vi.fn()}
        onRescheduleTask={onRescheduleTask}
      />
    );

    const dragItem = screen.getByTestId("tray-task-t-drag");
    const dayCol = screen.getByTestId(`calendar-day-column-${today}`);
    vi.spyOn(dayCol, "getBoundingClientRect").mockReturnValue({
      top: 100,
      left: 0,
      right: 200,
      bottom: 2404,
      width: 200,
      height: 2304,
      x: 0,
      y: 100,
      toJSON: () => {},
    });

    const dt1 = createDataTransfer();
    fireEvent.dragStart(dragItem, { dataTransfer: dt1 });
    // 100 + 984 = 1084 -> offsetY = 984px -> 984 / 96 * 60 = 615 min = 10:15:00
    const dragOverEv = createEvent.dragOver(dayCol);
    Object.defineProperty(dragOverEv, "clientY", { value: 1084 });
    Object.defineProperty(dragOverEv, "dataTransfer", { value: dt1 });
    fireEvent(dayCol, dragOverEv);
    expect(screen.getByTestId(`drop-indicator-${today}`)).toBeInTheDocument();

    const dropEv = createEvent.drop(dayCol);
    Object.defineProperty(dropEv, "clientY", { value: 1084 });
    Object.defineProperty(dropEv, "dataTransfer", { value: dt1 });
    fireEvent(dayCol, dropEv);
    expect(onRescheduleTask).toHaveBeenCalledWith("t-drag", {
      due_date: today,
      due_time: "10:15:00",
    });

    // Now drag scheduled task back to tray -> due_time: null
    const schedCard = screen.getByTestId("calendar-task-t-sched");
    const tray = screen.getByTestId("unscheduled-tray");
    const dt2 = createDataTransfer();
    fireEvent.dragStart(schedCard, { dataTransfer: dt2 });
    fireEvent.dragOver(tray, { dataTransfer: dt2 });
    fireEvent.drop(tray, { dataTransfer: dt2 });

    expect(onRescheduleTask).toHaveBeenCalledWith("t-sched", {
      due_time: null,
    });
  });
});
