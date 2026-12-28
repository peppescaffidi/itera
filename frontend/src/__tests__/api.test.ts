import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { api, ApiError, onAuthError } from "@/lib/api";
import { extensions } from "@/lib/extensions";

describe("api client", () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    global.fetch = vi.fn();
  });

  afterEach(() => {
    global.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it("fetches areas from /api/v1/areas", async () => {
    const mockAreas = [{ id: "a1", name: "Home", slug: "home", projects: [] }];
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify(mockAreas), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );

    const res = await api.getAreas();
    expect(res).toEqual(mockAreas);
    expect(global.fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/areas",
      expect.objectContaining({
        headers: expect.objectContaining({ "Content-Type": "application/json" }),
      })
    );
  });

  it("serializes task query parameters cleanly", async () => {
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify([]), { status: 200 })
    );

    await api.getTasks({ view: "today", priority: 1, q: "regalo" });
    const [url] = vi.mocked(global.fetch).mock.calls[0];
    expect(url).toBe(
      "http://localhost:8000/api/v1/tasks?view=today&priority=1&q=regalo"
    );
  });

  it("serializes start_date and end_date in api.getTasks", async () => {
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify([]), { status: 200 })
    );

    await api.getTasks({
      view: "upcoming",
      start_date: "2026-12-14",
      end_date: "2026-12-20",
    });
    const [url] = vi.mocked(global.fetch).mock.calls[0];
    expect(url).toContain("view=upcoming");
    expect(url).toContain("start_date=2026-12-14");
    expect(url).toContain("end_date=2026-12-20");
  });

  it("sends POST body for quickAddTask", async () => {
    const mockResponse = { task: { id: "t1", title: "Test" }, warnings: [] };
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify(mockResponse), { status: 201 })
    );

    const res = await api.quickAddTask("Test !!1");
    expect(res).toEqual(mockResponse);
    expect(global.fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/tasks/quick-add",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ text: "Test !!1" }),
      })
    );
  });

  it("handles 204 No Content on deleteTask", async () => {
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(null, { status: 204 })
    );

    await expect(api.deleteTask("t1")).resolves.toBeUndefined();
    expect(global.fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/tasks/t1",
      expect.objectContaining({ method: "DELETE" })
    );
  });

  it("throws ApiError with detail message on non-OK responses", async () => {
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Task not found" }), {
        status: 404,
      })
    );

    await expect(api.deleteTask("missing")).rejects.toThrow(ApiError);
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Task not found" }), {
        status: 404,
      })
    );
    await expect(api.deleteTask("missing")).rejects.toMatchObject({
      status: 404,
      message: "Task not found",
    });
  });

  it("fetches and updates annual plan and quarters", async () => {
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ id: "ap1", year: 2026 }), { status: 200 })
    );
    const plan = await api.getAnnualPlan(2026);
    expect(plan.year).toBe(2026);
    expect(global.fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/annual-plans/2026",
      expect.any(Object)
    );

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ id: "q1", quarter_number: 1, theme: "Focus" }), {
        status: 200,
      })
    );
    await api.updateQuarter(2026, 1, { theme: "Focus" });
    expect(global.fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/annual-plans/2026/quarters/1",
      expect.objectContaining({
        method: "PUT",
        body: JSON.stringify({ theme: "Focus" }),
      })
    );
  });

  it("supports goals CRUD and query filters", async () => {
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify([]), { status: 200 })
    );
    await api.getGoals({ year: 2026, goal_type: "habit" });
    const [url] = vi.mocked(global.fetch).mock.calls[0];
    expect(url).toBe(
      "http://localhost:8000/api/v1/goals?year=2026&goal_type=habit"
    );

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ id: "g1", title: "Leggere 12 libri" }), {
        status: 201,
      })
    );
    const created = await api.createGoal({ year: 2026, title: "Leggere 12 libri" });
    expect(created.id).toBe("g1");
  });

  it("supports weekly review current, snapshot, patch, and complete", async () => {
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ id: "wr1", status: "in_progress" }), {
        status: 200,
      })
    );
    await api.getCurrentWeeklyReview();
    expect(global.fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/weekly-reviews/current",
      expect.objectContaining({ method: "POST", body: JSON.stringify({}) })
    );

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ review_id: "wr1", overdue_tasks: [] }), {
        status: 200,
      })
    );
    const snap = await api.getWeeklyReviewSnapshot("wr1");
    expect(snap.review_id).toBe("wr1");

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ id: "wr1", status: "completed" }), {
        status: 200,
      })
    );
    const completed = await api.completeWeeklyReview("wr1");
    expect(completed.status).toBe("completed");

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          id: "wr1",
          weekly_goals: [{ id: "g1", text: "Goal 1", completed: true, notes: "Ottimo" }],
        }),
        { status: 200 }
      )
    );
    const patched = await api.patchWeeklyReviewGoal("wr1", "g1", {
      completed: true,
      notes: "Ottimo",
    });
    expect(patched.weekly_goals[0].notes).toBe("Ottimo");
    expect(global.fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/weekly-reviews/wr1/goals/g1",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({ completed: true, notes: "Ottimo" }),
      })
    );
  });

  it("supports calendar, AI settings, focus advisor, copilot, and AI chat endpoints", async () => {
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ connected: false, events: [], free_slots: [] }), {
        status: 200,
      })
    );
    await api.getCalendarEvents("2026-12-02", "2026-12-08");
    expect(vi.mocked(global.fetch).mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/calendar/events?start_date=2026-12-02&end_date=2026-12-08"
    );

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ ok: true, provider: "ollama", model: "llama3.2", message: "OK", latency_ms: 12 }), {
        status: 200,
      })
    );
    const testRes = await api.testAISettings({ provider: "ollama" });
    expect(testRes.ok).toBe(true);

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ summary: "Focus", recommendations: [] }), {
        status: 200,
      })
    );
    await api.askFocusAdvisor({ available_minutes: 30, energy_level: "low" });
    expect(global.fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/ai/focus-advisor",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ available_minutes: 30, energy_level: "low" }),
      })
    );

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(null, { status: 204 })
    );
    await api.clearAIChatHistory("default");
    expect(global.fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/ai/chat/history?session_id=default",
      expect.objectContaining({ method: "DELETE" })
    );
  });

  it("attaches Authorization Bearer header when auth extension is enabled and returns a token", async () => {
    vi.spyOn(extensions, "isAuthEnabled").mockReturnValueOnce(true);
    vi.spyOn(extensions, "getAuthHeaderToken").mockResolvedValueOnce(
      "fake-auth-token"
    );
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ email: "owner@example.com" }), {
        status: 200,
      })
    );

    const me = await api.auth.me();
    expect(me).toEqual({ email: "owner@example.com" });
    expect(global.fetch).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/auth/me",
      expect.objectContaining({
        headers: expect.objectContaining({
          "Content-Type": "application/json",
          Authorization: "Bearer fake-auth-token",
        }),
      })
    );
  });

  it("invokes onAuthError listeners on 401 and 403 responses", async () => {
    const listener = vi.fn();
    const unsubscribe = onAuthError(listener);

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Forbidden" }), { status: 403 })
    );
    await expect(api.auth.me()).rejects.toThrow(ApiError);
    expect(listener).toHaveBeenCalledWith(403);

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Unauthorized" }), { status: 401 })
    );
    await expect(api.auth.me()).rejects.toThrow(ApiError);
    expect(listener).toHaveBeenCalledWith(401);

    unsubscribe();

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Forbidden" }), { status: 403 })
    );
    await expect(api.auth.me()).rejects.toThrow(ApiError);
    expect(listener).toHaveBeenCalledTimes(2);
  });

  it("serializes has_location and place_id in api.getTasks", async () => {
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify([]), { status: 200 })
    );

    await api.getTasks({ has_location: true, place_id: "pl-1" });
    const [url] = vi.mocked(global.fetch).mock.calls[0];
    expect(url).toBe(
      "http://localhost:8000/api/v1/tasks?place_id=pl-1&has_location=true"
    );
  });

  it("supports places CRUD and location search endpoints", async () => {
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify([]), { status: 200 })
    );
    await api.getPlaces();
    expect(vi.mocked(global.fetch).mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/places"
    );

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify([]), { status: 200 })
    );
    await api.getPlaces(true);
    expect(vi.mocked(global.fetch).mock.calls[1][0]).toBe(
      "http://localhost:8000/api/v1/places?include_archived=true"
    );

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ id: "pl-1", name: "Comune" }), { status: 201 })
    );
    const created = await api.createPlace({
      name: "Comune",
      latitude: 38.09,
      longitude: 14.68,
    });
    expect(created.id).toBe("pl-1");
    expect(vi.mocked(global.fetch).mock.calls[2][1]).toMatchObject({
      method: "POST",
    });

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ id: "pl-1", radius_meters: 250 }), { status: 200 })
    );
    await api.updatePlace("pl-1", { radius_meters: 250 });
    expect(vi.mocked(global.fetch).mock.calls[3][0]).toBe(
      "http://localhost:8000/api/v1/places/pl-1"
    );

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(null, { status: 204 })
    );
    await api.deletePlace("pl-1");
    expect(vi.mocked(global.fetch).mock.calls[4][1]).toMatchObject({
      method: "DELETE",
    });

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ provider: "photon", results: [] }), { status: 200 })
    );
    await api.searchLocations("Comune Torrenova", 38.1, 14.7);
    expect(vi.mocked(global.fetch).mock.calls[5][0]).toBe(
      "http://localhost:8000/api/v1/locations/search?q=Comune+Torrenova&lat=38.1&lng=14.7"
    );
  });

  it("supports location settings, token rotation, visits, timeline import, and checkin", async () => {
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ enabled: true, places_provider: "photon" }), {
        status: 200,
      })
    );
    await api.getLocationSettings();
    expect(vi.mocked(global.fetch).mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/locations/settings"
    );

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ enabled: false }), { status: 200 })
    );
    await api.updateLocationSettings({ enabled: false, min_dwell_seconds: 180 });
    expect(vi.mocked(global.fetch).mock.calls[1][1]).toMatchObject({
      method: "PUT",
      body: JSON.stringify({ enabled: false, min_dwell_seconds: 180 }),
    });

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ webhook_token: "tok-123" }), { status: 200 })
    );
    const rotated = await api.rotateLocationWebhookToken();
    expect(rotated.webhook_token).toBe("tok-123");
    expect(vi.mocked(global.fetch).mock.calls[2][0]).toBe(
      "http://localhost:8000/api/v1/locations/settings/rotate-token"
    );

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ groups: [], total_pending_tasks: 0 }), { status: 200 })
    );
    await api.getPendingVisits();
    expect(vi.mocked(global.fetch).mock.calls[3][0]).toBe(
      "http://localhost:8000/api/v1/locations/visits/pending"
    );

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ visit: { id: "v-1", status: "completed" } }), {
        status: 200,
      })
    );
    await api.resolveVisit("v-1", {
      action: "complete",
      followup: { title: "Ricontattare", status: "waiting_for", priority: 2 },
    });
    expect(vi.mocked(global.fetch).mock.calls[4][0]).toBe(
      "http://localhost:8000/api/v1/locations/visits/v-1/resolve"
    );

    const rawTimeline = JSON.stringify({ semanticSegments: [] });
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({ segments_scanned: 3, visits_matched: 1, pending_created: 1 }),
        { status: 200 }
      )
    );
    const imported = await api.importTimelineJson(rawTimeline, 14);
    expect(imported.pending_created).toBe(1);
    expect(vi.mocked(global.fetch).mock.calls[5][0]).toBe(
      "http://localhost:8000/api/v1/locations/import/timeline?days=14"
    );
    expect(vi.mocked(global.fetch).mock.calls[5][1]).toMatchObject({
      method: "POST",
      body: rawTimeline,
      headers: expect.objectContaining({ "Content-Type": "application/json" }),
    });

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          last_position: { latitude: 38.09, longitude: 14.68, source: "browser_checkin" },
          matched_count: 1,
          pending_visits: [],
        }),
        { status: 200 }
      )
    );
    const checkin = await api.checkinLocation({
      latitude: 38.09,
      longitude: 14.68,
      accuracy_meters: 25,
    });
    expect(checkin.matched_count).toBe(1);
    expect(vi.mocked(global.fetch).mock.calls[6][0]).toBe(
      "http://localhost:8000/api/v1/locations/checkin"
    );
  });

  it("supports leisure items CRUD, counts, promote-task, taste profile, and leisure advisor", async () => {
    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify([]), { status: 200 })
    );
    await api.getLeisureItems({
      view: "active",
      category: "book",
      energy_level: "low",
      max_minutes: 45,
      q: "dune",
    });
    const [listUrl] = vi.mocked(global.fetch).mock.calls[0];
    expect(listUrl).toBe(
      "http://localhost:8000/api/v1/leisure/items?view=active&category=book&energy_level=low&max_minutes=45&q=dune"
    );

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          to_consume: 3,
          in_progress: 1,
          paused: 1,
          completed: 5,
          dropped: 1,
          active_total: 5,
          history_total: 6,
          by_category: { book: 2, movie: 1, series: 0, video: 0, course: 1, podcast: 0, game: 0 },
          completed_by_category: { book: 3, movie: 2, series: 0, video: 0, course: 0, podcast: 0, game: 0 },
        }),
        { status: 200 }
      )
    );
    const counts = await api.getLeisureCounts();
    expect(counts.in_progress).toBe(1);
    expect(vi.mocked(global.fetch).mock.calls[1][0]).toBe(
      "http://localhost:8000/api/v1/leisure/counts"
    );

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ id: "l-1", title: "Dune", category: "book" }), {
        status: 201,
      })
    );
    const created = await api.createLeisureItem({ title: "Dune", category: "book" });
    expect(created.id).toBe("l-1");
    expect(vi.mocked(global.fetch).mock.calls[2][1]).toMatchObject({
      method: "POST",
      body: JSON.stringify({ title: "Dune", category: "book" }),
    });

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ id: "l-1", status: "in_progress", rating: 5 }), {
        status: 200,
      })
    );
    await api.updateLeisureItem("l-1", { status: "in_progress", rating: 5 });
    expect(vi.mocked(global.fetch).mock.calls[3][0]).toBe(
      "http://localhost:8000/api/v1/leisure/items/l-1"
    );
    expect(vi.mocked(global.fetch).mock.calls[3][1]).toMatchObject({
      method: "PATCH",
      body: JSON.stringify({ status: "in_progress", rating: 5 }),
    });

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          item: { id: "l-1", linked_task_id: "t-99", linked_task_title: "Leggere Dune" },
          task: { id: "t-99", title: "Leggere Dune" },
        }),
        { status: 200 }
      )
    );
    const promoted = await api.promoteLeisureToTask("l-1", { status: "active" });
    expect(promoted.task.id).toBe("t-99");
    expect(vi.mocked(global.fetch).mock.calls[4][0]).toBe(
      "http://localhost:8000/api/v1/leisure/items/l-1/promote-task"
    );

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(null, { status: 204 })
    );
    await api.deleteLeisureItem("l-1");
    expect(vi.mocked(global.fetch).mock.calls[5][1]).toMatchObject({
      method: "DELETE",
    });

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          bio_preferences: "Amo la fantascienza",
          favorite_tags: ["sci-fi"],
          avoid_tags: ["horror"],
        }),
        { status: 200 }
      )
    );
    const profile = await api.getLeisureProfile();
    expect(profile.favorite_tags).toEqual(["sci-fi"]);

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          bio_preferences: "Amo la fantascienza e saggi",
          favorite_tags: ["sci-fi", "storia"],
          avoid_tags: ["horror"],
        }),
        { status: 200 }
      )
    );
    await api.updateLeisureProfile({
      bio_preferences: "Amo la fantascienza e saggi",
      favorite_tags: ["sci-fi", "storia"],
      avoid_tags: ["horror"],
    });
    expect(vi.mocked(global.fetch).mock.calls[7][1]).toMatchObject({
      method: "PUT",
    });

    vi.mocked(global.fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          summary: "Perfetto per stasera",
          recommendations: [],
          provider: "ollama",
          model: "llama3.2",
          generated_at: "2026-12-16T21:00:00Z",
        }),
        { status: 200 }
      )
    );
    await api.askLeisureAdvisor({
      available_minutes: 45,
      energy_level: "low",
      mode: "mix",
      categories: ["book", "movie"],
      mood_note: "qualcosa di leggero",
    });
    expect(vi.mocked(global.fetch).mock.calls[8][0]).toBe(
      "http://localhost:8000/api/v1/ai/leisure-advisor"
    );
    expect(vi.mocked(global.fetch).mock.calls[8][1]).toMatchObject({
      method: "POST",
      body: JSON.stringify({
        available_minutes: 45,
        energy_level: "low",
        mode: "mix",
        categories: ["book", "movie"],
        mood_note: "qualcosa di leggero",
      }),
    });
  });

  it("supports podcast shows, show_title/source leisure filters, and podcast/Spotify integration endpoints", async () => {
    vi.mocked(global.fetch)
      .mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({}), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({}), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({ token: "t", token_masked: "t...", webhook_url: "u" }),
          { status: 200 }
        )
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ auth_url: "https://spotify" }), {
          status: 200,
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ synced: true }), { status: 200 })
      )
      .mockResolvedValueOnce(new Response(null, { status: 204 }));

    await api.getLeisureItems({
      view: "active",
      category: "podcast",
      show_title: "Pulp Podcast",
      source: "apple_podcasts",
    });
    expect(vi.mocked(global.fetch).mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/leisure/items?view=active&category=podcast&show_title=Pulp+Podcast&source=apple_podcasts"
    );

    await api.getPodcastShows("active");
    expect(vi.mocked(global.fetch).mock.calls[1][0]).toBe(
      "http://localhost:8000/api/v1/leisure/podcast-shows?view=active"
    );

    await api.getPodcastIntegrationsStatus();
    expect(vi.mocked(global.fetch).mock.calls[2][0]).toBe(
      "http://localhost:8000/api/v1/integrations/podcasts/status"
    );

    await api.updatePodcastSyncSettings({
      apple_podcasts_enabled: false,
      lookback_days: 90,
      min_played_seconds: 120,
      min_played_pct: 10,
    });
    expect(vi.mocked(global.fetch).mock.calls[3][0]).toBe(
      "http://localhost:8000/api/v1/integrations/podcasts/settings"
    );
    expect(vi.mocked(global.fetch).mock.calls[3][1]).toMatchObject({
      method: "PATCH",
      body: JSON.stringify({
        apple_podcasts_enabled: false,
        lookback_days: 90,
        min_played_seconds: 120,
        min_played_pct: 10,
      }),
    });

    await api.rotateApplePodcastsToken();
    expect(vi.mocked(global.fetch).mock.calls[4][0]).toBe(
      "http://localhost:8000/api/v1/integrations/podcasts/apple/token/rotate"
    );
    expect(vi.mocked(global.fetch).mock.calls[4][1]).toMatchObject({
      method: "POST",
    });

    await api.startSpotifyOAuth();
    expect(vi.mocked(global.fetch).mock.calls[5][0]).toBe(
      "http://localhost:8000/api/v1/integrations/spotify/oauth/start"
    );

    await api.syncSpotifyPodcasts(true);
    expect(vi.mocked(global.fetch).mock.calls[6][0]).toBe(
      "http://localhost:8000/api/v1/integrations/spotify/sync?if_stale=true"
    );
    expect(vi.mocked(global.fetch).mock.calls[6][1]).toMatchObject({
      method: "POST",
    });

    await api.disconnectSpotify();
    expect(vi.mocked(global.fetch).mock.calls[7][0]).toBe(
      "http://localhost:8000/api/v1/integrations/spotify/disconnect"
    );
    expect(vi.mocked(global.fetch).mock.calls[7][1]).toMatchObject({
      method: "DELETE",
    });
  });

  it("serializes habit_id in api.getTasks and exercises api.habits endpoints", async () => {
    vi.mocked(global.fetch)
      .mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            date: "2026-12-19",
            due_today_count: 1,
            completed_today_count: 0,
            at_risk_streak_count: 0,
            habits: [],
          }),
          { status: 200 }
        )
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ id: "h1", title: "Meditazione" }), {
          status: 201,
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ habit: { id: "h1" }, log: null }), {
          status: 201,
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ habit: { id: "h1" }, log: { id: "l1" } }), {
          status: 201,
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ id: "t1", habit_id: "h1" }), {
          status: 201,
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ habit_id: "h1", cells: [], logs: [] }), {
          status: 200,
        })
      )
      .mockResolvedValueOnce(new Response(null, { status: 204 }));

    await api.getTasks({ habit_id: "h1" });
    expect(vi.mocked(global.fetch).mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/tasks?habit_id=h1"
    );

    await api.habits.list({ status: "active", cadence_type: "daily" });
    expect(vi.mocked(global.fetch).mock.calls[1][0]).toBe(
      "http://localhost:8000/api/v1/habits?status=active&cadence_type=daily"
    );

    await api.habits.today("2026-12-19");
    expect(vi.mocked(global.fetch).mock.calls[2][0]).toBe(
      "http://localhost:8000/api/v1/habits/today?reference_date=2026-12-19"
    );

    await api.habits.create({ title: "Meditazione", cadence_type: "daily" });
    expect(vi.mocked(global.fetch).mock.calls[3][0]).toBe(
      "http://localhost:8000/api/v1/habits"
    );
    expect(vi.mocked(global.fetch).mock.calls[3][1]).toMatchObject({
      method: "POST",
    });

    await api.habits.log("h1", { mode: "set", value: 1 });
    expect(vi.mocked(global.fetch).mock.calls[4][0]).toBe(
      "http://localhost:8000/api/v1/habits/h1/logs"
    );

    await api.habits.freeze("h1", { log_date: "2026-12-18" });
    expect(vi.mocked(global.fetch).mock.calls[5][0]).toBe(
      "http://localhost:8000/api/v1/habits/h1/freeze"
    );

    await api.habits.createTask("h1", { priority: 2 });
    expect(vi.mocked(global.fetch).mock.calls[6][0]).toBe(
      "http://localhost:8000/api/v1/habits/h1/create-task"
    );

    await api.habits.history("h1", "2026-09-20", "2026-12-19");
    expect(vi.mocked(global.fetch).mock.calls[7][0]).toBe(
      "http://localhost:8000/api/v1/habits/h1/logs?start_date=2026-09-20&end_date=2026-12-19"
    );

    await api.habits.delete("h1");
    expect(vi.mocked(global.fetch).mock.calls[8][0]).toBe(
      "http://localhost:8000/api/v1/habits/h1"
    );
    expect(vi.mocked(global.fetch).mock.calls[8][1]).toMatchObject({
      method: "DELETE",
    });
  });
});
