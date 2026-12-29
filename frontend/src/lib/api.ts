import type {
  AIChatOut,
  AIMessageOut,
  AISettingsOut,
  AISettingsUpdateIn,
  AITestIn,
  AITestOut,
  AnnualPlanOut,
  AnnualPlanUpdateIn,
  ApplePodcastsTokenRotateOut,
  AreaWithProjects,
  CalendarEventsOut,
  CalendarOAuthStartOut,
  CalendarStatusOut,
  CalendarSyncOut,
  CheckinIn,
  CheckinOut,
  CoachingMode,
  FocusAdvisorOut,
  FocusAdvisorRequestIn,
  GoalCoachDraftRequestIn,
  GoalCoachDraftResponse,
  GoalCreateIn,
  GoalDetailOut,
  GoalOut,
  GoalQueryParams,
  GoalUpdateIn,
  HabitCreate,
  HabitCreateTaskRequest,
  HabitDetailOut,
  HabitFreezeCreate,
  HabitHistoryOut,
  HabitLogCreate,
  HabitLogMutationOut,
  HabitOut,
  HabitQueryParams,
  HabitTodaySummaryOut,
  HabitUpdate,
  HealthSettingsOut,
  HealthSettingsUpdate,
  HealthSummaryOut,
  LeisureAdvisorOut,
  LeisureAdvisorRequestIn,
  LeisureCountsOut,
  LeisureItemCreateIn,
  LeisureItemOut,
  LeisureItemUpdateIn,
  LeisureProfileOut,
  LeisureProfileUpdateIn,
  LeisurePromoteTaskIn,
  LeisurePromoteTaskOut,
  LeisureQueryParams,
  LocationSearchOut,
  LocationSettingsOut,
  LocationSettingsUpdateIn,
  McpScopeType,
  McpSettingsOut,
  McpSettingsUpdateIn,
  McpTokenCreateIn,
  McpTokenCreateOut,
  OAuthConsentDecisionOut,
  OAuthConsentInfoOut,
  OnePagerOut,
  ParsePreviewOut,
  PendingVisitsOut,
  PlaceCreateIn,
  PlaceOut,
  PlaceUpdateIn,
  PodcastIntegrationsStatusOut,
  PodcastShowSummaryOut,
  PodcastSyncSettingsUpdateIn,
  ProjectCreateIn,
  ProjectNode,
  ProjectUpdateIn,
  QuarterOut,
  QuarterlyReviewUpdateIn,
  QuarterUpdateIn,
  QuickAddOut,
  SmartActionLinkTaskOut,
  SpotifyOAuthStartOut,
  SpotifySyncOut,
  TaskCounts,
  TaskCreateIn,
  TaskOut,
  TaskQueryParams,
  TaskUpdateIn,
  TimelineImportOut,
  VisitResolveIn,
  VisitResolveOut,
  WebhookTokenRotateOut,
  WeeklyGoalPatchIn,
  WeeklyReviewCopilotOut,
  WeeklyReviewOut,
  WeeklyReviewSnapshotOut,
  WeeklyReviewUpdateIn,
  WikiEntityLinkOut,
  WikiEntityType,
  WikiFolderOut,
  WikiLinkedNoteOut,
  WikiNoteOut,
  WikiTreeOut,
} from "./types";

import { extensions } from "./extensions";
import { getRuntimeConfig } from "./runtime-config";

export function getApiBaseUrl(): string {
  return getRuntimeConfig().apiUrl;
}

export const API_BASE_URL = getRuntimeConfig().apiUrl;

export type AuthErrorStatus = 401 | 403;
type AuthErrorListener = (status: AuthErrorStatus) => void;

const authErrorListeners = new Set<AuthErrorListener>();

/**
 * Registers a listener invoked whenever an API response returns 401 or 403.
 * Returns an unsubscribe function.
 */
export function onAuthError(cb: AuthErrorListener): () => void {
  authErrorListeners.add(cb);
  return () => {
    authErrorListeners.delete(cb);
  };
}

export class ApiError extends Error {
  status: number;
  detail?: unknown;

  constructor(message: string, status: number, detail?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  return request<T>(path, init);
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const url = `${getApiBaseUrl()}${path}`;
  const authHeaders: Record<string, string> = {};
  if (extensions.isAuthEnabled()) {
    const token = await extensions.getAuthHeaderToken();
    if (token) {
      authHeaders.Authorization = `Bearer ${token}`;
    }
  }

  const response = await fetch(url, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders,
      ...init.headers,
    },
  });

  if (!response.ok) {
    if (response.status === 401 || response.status === 403) {
      const status = response.status;
      authErrorListeners.forEach((listener) => listener(status));
    }
    let message = `HTTP ${response.status}`;
    let detail: unknown = undefined;
    try {
      const body = await response.json();
      detail = body;
      if (typeof body?.detail === "string") {
        message = body.detail;
      } else if (
        body?.detail &&
        typeof body.detail === "object" &&
        typeof body.detail.message === "string"
      ) {
        message = body.detail.message;
      } else if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
        message = body.detail[0].msg;
      }
    } catch {
      // Ignore JSON parse failure on error body
    }
    throw new ApiError(message, response.status, detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

function buildQueryString(params?: TaskQueryParams): string {
  if (!params) return "";
  const search = new URLSearchParams();
  if (params.view) search.set("view", params.view);
  if (params.area_id) search.set("area_id", params.area_id);
  if (params.project_id) search.set("project_id", params.project_id);
  if (params.habit_id) search.set("habit_id", params.habit_id);
  if (params.place_id) search.set("place_id", params.place_id);
  if (params.has_location !== undefined) {
    search.set("has_location", String(params.has_location));
  }
  if (params.priority !== undefined) {
    search.set("priority", String(params.priority));
  }
  if (params.q && params.q.trim()) search.set("q", params.q.trim());
  if (params.start_date) search.set("start_date", params.start_date);
  if (params.end_date) search.set("end_date", params.end_date);
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

function buildGoalQueryString(params?: GoalQueryParams): string {
  if (!params) return "";
  const search = new URLSearchParams();
  if (params.year !== undefined) search.set("year", String(params.year));
  if (params.quarter_id) search.set("quarter_id", params.quarter_id);
  if (params.area_id) search.set("area_id", params.area_id);
  if (params.goal_type) search.set("goal_type", params.goal_type);
  if (params.status) search.set("status", params.status);
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

function buildLeisureQueryString(params?: LeisureQueryParams): string {
  if (!params) return "";
  const search = new URLSearchParams();
  if (params.view) search.set("view", params.view);
  if (params.status) search.set("status", params.status);
  if (params.category) search.set("category", params.category);
  if (params.energy_level) search.set("energy_level", params.energy_level);
  if (params.max_minutes !== undefined) {
    search.set("max_minutes", String(params.max_minutes));
  }
  if (params.area_id) search.set("area_id", params.area_id);
  if (params.tag && params.tag.trim()) search.set("tag", params.tag.trim());
  if (params.q && params.q.trim()) search.set("q", params.q.trim());
  if (params.show_title && params.show_title.trim()) {
    search.set("show_title", params.show_title.trim());
  }
  if (params.source) search.set("source", params.source);
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

function buildHabitQueryString(params?: HabitQueryParams): string {
  if (!params) return "";
  const search = new URLSearchParams();
  if (params.status) search.set("status", params.status);
  if (params.area_id) search.set("area_id", params.area_id);
  if (params.goal_id) search.set("goal_id", params.goal_id);
  if (params.cadence_type) search.set("cadence_type", params.cadence_type);
  if (params.include_archived !== undefined) {
    search.set("include_archived", String(params.include_archived));
  }
  if (params.reference_date) search.set("reference_date", params.reference_date);
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

export const api = {
  // Auth
  auth: {
    me: (): Promise<{ email: string; user_id?: string; display_name?: string | null }> =>
      request<{ email: string; user_id?: string; display_name?: string | null }>("/api/v1/auth/me"),
  },

  deleteAccount: (): Promise<{ status: string }> =>
    request<{ status: string }>("/api/v1/auth/account", {
      method: "DELETE",
      body: JSON.stringify({ confirm: "DELETE" }),
    }),

  // Areas & Projects
  getAreas: (): Promise<AreaWithProjects[]> =>
    request<AreaWithProjects[]>("/api/v1/areas"),

  createProject: (data: ProjectCreateIn): Promise<ProjectNode> =>
    request<ProjectNode>("/api/v1/projects", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  updateProject: (id: string, data: ProjectUpdateIn): Promise<ProjectNode> =>
    request<ProjectNode>(`/api/v1/projects/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  deleteProject: (id: string): Promise<void> =>
    request<void>(`/api/v1/projects/${id}`, {
      method: "DELETE",
    }),

  // Tasks
  getTaskCounts: (): Promise<TaskCounts> =>
    request<TaskCounts>("/api/v1/tasks/counts"),

  getTasks: (params?: TaskQueryParams): Promise<TaskOut[]> =>
    request<TaskOut[]>(`/api/v1/tasks${buildQueryString(params)}`),

  createTask: (data: TaskCreateIn): Promise<TaskOut> =>
    request<TaskOut>("/api/v1/tasks", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  parsePreview: (
    rawText: string,
    context?: import("./types").QuickAddContext
  ): Promise<ParsePreviewOut> =>
    request<ParsePreviewOut>("/api/v1/tasks/parse-preview", {
      method: "POST",
      body: JSON.stringify({ text: rawText, ...context }),
    }),

  quickAddTask: (
    rawText: string,
    context?: import("./types").QuickAddContext
  ): Promise<QuickAddOut> =>
    request<QuickAddOut>("/api/v1/tasks/quick-add", {
      method: "POST",
      body: JSON.stringify({ text: rawText, ...context }),
    }),

  updateTask: (id: string, data: TaskUpdateIn): Promise<TaskOut> =>
    request<TaskOut>(`/api/v1/tasks/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  completeTask: (id: string): Promise<TaskOut> =>
    request<TaskOut>(`/api/v1/tasks/${id}/complete`, {
      method: "POST",
    }),

  deleteTask: (id: string): Promise<void> =>
    request<void>(`/api/v1/tasks/${id}`, {
      method: "DELETE",
    }),

  // Annual Plans & Quarters (M1.2)
  getAnnualPlan: (year: number): Promise<AnnualPlanOut> =>
    request<AnnualPlanOut>(`/api/v1/annual-plans/${year}`),

  updateAnnualPlan: (
    year: number,
    data: AnnualPlanUpdateIn
  ): Promise<AnnualPlanOut> =>
    request<AnnualPlanOut>(`/api/v1/annual-plans/${year}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),

  updateQuarter: (
    year: number,
    quarterNumber: number,
    data: QuarterUpdateIn
  ): Promise<QuarterOut> =>
    request<QuarterOut>(
      `/api/v1/annual-plans/${year}/quarters/${quarterNumber}`,
      {
        method: "PUT",
        body: JSON.stringify(data),
      }
    ),

  updateQuarterlyReview: (
    year: number,
    quarterNumber: number,
    data: QuarterlyReviewUpdateIn
  ): Promise<QuarterOut> =>
    request<QuarterOut>(
      `/api/v1/annual-plans/${year}/quarters/${quarterNumber}/review`,
      {
        method: "PUT",
        body: JSON.stringify(data),
      }
    ),

  getAnnualPlanOnePager: (year: number): Promise<OnePagerOut> =>
    request<OnePagerOut>(`/api/v1/annual-plans/${year}/one-pager`),

  // Goals (M1.2)
  getGoals: (params?: GoalQueryParams): Promise<GoalOut[]> =>
    request<GoalOut[]>(`/api/v1/goals${buildGoalQueryString(params)}`),

  getGoalDetail: (id: string): Promise<GoalDetailOut> =>
    request<GoalDetailOut>(`/api/v1/goals/${id}`),

  createGoal: (data: GoalCreateIn): Promise<GoalOut> =>
    request<GoalOut>("/api/v1/goals", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  updateGoal: (id: string, data: GoalUpdateIn): Promise<GoalOut> =>
    request<GoalOut>(`/api/v1/goals/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  deleteGoal: (id: string): Promise<void> =>
    request<void>(`/api/v1/goals/${id}`, {
      method: "DELETE",
    }),

  reorderGoals: (goalIds: string[]): Promise<GoalOut[]> =>
    request<GoalOut[]>("/api/v1/goals/reorder", {
      method: "POST",
      body: JSON.stringify({ goal_ids: goalIds }),
    }),

  linkSmartActionToTask: (
    goalId: string,
    actionId: string,
    taskId?: string | null
  ): Promise<SmartActionLinkTaskOut> =>
    request<SmartActionLinkTaskOut>(
      `/api/v1/goals/${goalId}/smart-actions/${encodeURIComponent(actionId)}/link-task`,
      {
        method: "POST",
        body: JSON.stringify(taskId ? { task_id: taskId } : {}),
      }
    ),

  // Weekly Reviews (M1.2)
  getCurrentWeeklyReview: (referenceDate?: string): Promise<WeeklyReviewOut> =>
    request<WeeklyReviewOut>("/api/v1/weekly-reviews/current", {
      method: "POST",
      body: JSON.stringify(
        referenceDate ? { reference_date: referenceDate } : {}
      ),
    }),

  getWeeklyReviews: (): Promise<WeeklyReviewOut[]> =>
    request<WeeklyReviewOut[]>("/api/v1/weekly-reviews"),

  getWeeklyReview: (id: string): Promise<WeeklyReviewOut> =>
    request<WeeklyReviewOut>(`/api/v1/weekly-reviews/${id}`),

  getWeeklyReviewSnapshot: (id: string): Promise<WeeklyReviewSnapshotOut> =>
    request<WeeklyReviewSnapshotOut>(`/api/v1/weekly-reviews/${id}/snapshot`),

  updateWeeklyReview: (
    id: string,
    data: WeeklyReviewUpdateIn
  ): Promise<WeeklyReviewOut> =>
    request<WeeklyReviewOut>(`/api/v1/weekly-reviews/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  completeWeeklyReview: (id: string): Promise<WeeklyReviewOut> =>
    request<WeeklyReviewOut>(`/api/v1/weekly-reviews/${id}/complete`, {
      method: "POST",
    }),

  patchWeeklyReviewGoal: (
    reviewId: string,
    goalId: string,
    data: WeeklyGoalPatchIn
  ): Promise<WeeklyReviewOut> =>
    request<WeeklyReviewOut>(
      `/api/v1/weekly-reviews/${reviewId}/goals/${goalId}`,
      {
        method: "PATCH",
        body: JSON.stringify(data),
      }
    ),

  // Google Calendar (M1.3)
  getCalendarStatus: (): Promise<CalendarStatusOut> =>
    request<CalendarStatusOut>("/api/v1/calendar/status"),

  startCalendarOAuth: (): Promise<CalendarOAuthStartOut> =>
    request<CalendarOAuthStartOut>("/api/v1/calendar/oauth/start"),

  updateSelectedCalendars: (
    selected_calendar_ids: string[]
  ): Promise<CalendarStatusOut> =>
    request<CalendarStatusOut>("/api/v1/calendar/calendars", {
      method: "PUT",
      body: JSON.stringify({ selected_calendar_ids }),
    }),

  syncCalendar: (): Promise<CalendarSyncOut> =>
    request<CalendarSyncOut>("/api/v1/calendar/sync", {
      method: "POST",
    }),

  getCalendarEvents: (
    startDate: string,
    endDate: string
  ): Promise<CalendarEventsOut> =>
    request<CalendarEventsOut>(
      `/api/v1/calendar/events?start_date=${encodeURIComponent(
        startDate
      )}&end_date=${encodeURIComponent(endDate)}`
    ),

  disconnectCalendar: (): Promise<void> =>
    request<void>("/api/v1/calendar/disconnect", {
      method: "DELETE",
    }),

  // AI Settings (M1.3)
  getAISettings: (): Promise<AISettingsOut> =>
    request<AISettingsOut>("/api/v1/settings/ai"),

  updateAISettings: (data: AISettingsUpdateIn): Promise<AISettingsOut> =>
    request<AISettingsOut>("/api/v1/settings/ai", {
      method: "PUT",
      body: JSON.stringify(data),
    }),

  testAISettings: (data: AITestIn = {}): Promise<AITestOut> =>
    request<AITestOut>("/api/v1/settings/ai/test", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  // AI Assistant (M1.3)
  askFocusAdvisor: (
    data: FocusAdvisorRequestIn = {}
  ): Promise<FocusAdvisorOut> =>
    request<FocusAdvisorOut>("/api/v1/ai/focus-advisor", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  generateWeeklyReviewCopilot: (
    reviewId: string
  ): Promise<WeeklyReviewCopilotOut> =>
    request<WeeklyReviewCopilotOut>("/api/v1/ai/weekly-review-copilot", {
      method: "POST",
      body: JSON.stringify({ review_id: reviewId }),
    }),

  getAIChatHistory: (
    sessionId = "default",
    limit = 30
  ): Promise<AIMessageOut[]> =>
    request<AIMessageOut[]>(
      `/api/v1/ai/chat/history?session_id=${encodeURIComponent(
        sessionId
      )}&limit=${limit}`
    ),

  sendAIChatMessage: (
    message: string,
    sessionId = "default",
    coachingOptions?: {
      coaching_mode?: CoachingMode | null;
      year?: number | null;
      quarter_number?: number | null;
    }
  ): Promise<AIChatOut> =>
    request<AIChatOut>("/api/v1/ai/chat", {
      method: "POST",
      body: JSON.stringify({
        message,
        session_id: sessionId,
        ...(coachingOptions?.coaching_mode !== undefined
          ? { coaching_mode: coachingOptions.coaching_mode }
          : {}),
        ...(coachingOptions?.year !== undefined
          ? { year: coachingOptions.year }
          : {}),
        ...(coachingOptions?.quarter_number !== undefined
          ? { quarter_number: coachingOptions.quarter_number }
          : {}),
      }),
    }),

  generateGoalCoachDraft: (
    data: GoalCoachDraftRequestIn
  ): Promise<GoalCoachDraftResponse> =>
    request<GoalCoachDraftResponse>("/api/v1/ai/goal-coach-draft", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  clearAIChatHistory: (sessionId = "default"): Promise<void> =>
    request<void>(
      `/api/v1/ai/chat/history?session_id=${encodeURIComponent(sessionId)}`,
      { method: "DELETE" }
    ),

  // Places & Location Tracking (GTA Mission Map)
  getPlaces: (includeArchived = false): Promise<PlaceOut[]> =>
    request<PlaceOut[]>(
      `/api/v1/places${includeArchived ? "?include_archived=true" : ""}`
    ),

  createPlace: (data: PlaceCreateIn): Promise<PlaceOut> =>
    request<PlaceOut>("/api/v1/places", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  updatePlace: (id: string, data: PlaceUpdateIn): Promise<PlaceOut> =>
    request<PlaceOut>(`/api/v1/places/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  deletePlace: (id: string): Promise<void> =>
    request<void>(`/api/v1/places/${id}`, {
      method: "DELETE",
    }),

  searchLocations: (
    q: string,
    lat?: number,
    lng?: number
  ): Promise<LocationSearchOut> => {
    const search = new URLSearchParams({ q: q.trim() });
    if (lat !== undefined && lng !== undefined) {
      search.set("lat", String(lat));
      search.set("lng", String(lng));
    }
    return request<LocationSearchOut>(
      `/api/v1/locations/search?${search.toString()}`
    );
  },

  getLocationSettings: (): Promise<LocationSettingsOut> =>
    request<LocationSettingsOut>("/api/v1/locations/settings"),

  updateLocationSettings: (
    data: LocationSettingsUpdateIn
  ): Promise<LocationSettingsOut> =>
    request<LocationSettingsOut>("/api/v1/locations/settings", {
      method: "PUT",
      body: JSON.stringify(data),
    }),

  rotateLocationWebhookToken: (): Promise<WebhookTokenRotateOut> =>
    request<WebhookTokenRotateOut>("/api/v1/locations/settings/rotate-token", {
      method: "POST",
    }),

  getPendingVisits: (): Promise<PendingVisitsOut> =>
    request<PendingVisitsOut>("/api/v1/locations/visits/pending"),

  resolveVisit: (
    visitId: string,
    data: VisitResolveIn
  ): Promise<VisitResolveOut> =>
    request<VisitResolveOut>(`/api/v1/locations/visits/${visitId}/resolve`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  importTimelineJson: (
    jsonText: string,
    days = 7
  ): Promise<TimelineImportOut> =>
    request<TimelineImportOut>(
      `/api/v1/locations/import/timeline?days=${encodeURIComponent(String(days))}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: jsonText,
      }
    ),

  checkinLocation: (data: CheckinIn): Promise<CheckinOut> =>
    request<CheckinOut>("/api/v1/locations/checkin", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  // Tempo libero (Leisure Library & Evening AI Advisor)
  getLeisureItems: (params?: LeisureQueryParams): Promise<LeisureItemOut[]> =>
    request<LeisureItemOut[]>(
      `/api/v1/leisure/items${buildLeisureQueryString(params)}`
    ),

  getLeisureItem: (id: string): Promise<LeisureItemOut> =>
    request<LeisureItemOut>(`/api/v1/leisure/items/${id}`),

  getLeisureCounts: (): Promise<LeisureCountsOut> =>
    request<LeisureCountsOut>("/api/v1/leisure/counts"),

  createLeisureItem: (data: LeisureItemCreateIn): Promise<LeisureItemOut> =>
    request<LeisureItemOut>("/api/v1/leisure/items", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  updateLeisureItem: (
    id: string,
    data: LeisureItemUpdateIn
  ): Promise<LeisureItemOut> =>
    request<LeisureItemOut>(`/api/v1/leisure/items/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  deleteLeisureItem: (id: string): Promise<void> =>
    request<void>(`/api/v1/leisure/items/${id}`, {
      method: "DELETE",
    }),

  approveLeisureItem: (id: string): Promise<LeisureItemOut> =>
    request<LeisureItemOut>(`/api/v1/leisure/items/${id}/approve`, {
      method: "POST",
    }),

  rejectLeisureItem: (id: string): Promise<LeisureItemOut> =>
    request<LeisureItemOut>(`/api/v1/leisure/items/${id}/reject`, {
      method: "POST",
    }),

  promoteLeisureToTask: (
    id: string,
    data: LeisurePromoteTaskIn = {}
  ): Promise<LeisurePromoteTaskOut> =>
    request<LeisurePromoteTaskOut>(`/api/v1/leisure/items/${id}/promote-task`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getLeisureProfile: (): Promise<LeisureProfileOut> =>
    request<LeisureProfileOut>("/api/v1/leisure/profile"),

  updateLeisureProfile: (
    data: LeisureProfileUpdateIn
  ): Promise<LeisureProfileOut> =>
    request<LeisureProfileOut>("/api/v1/leisure/profile", {
      method: "PUT",
      body: JSON.stringify(data),
    }),

  askLeisureAdvisor: (
    data: LeisureAdvisorRequestIn = {}
  ): Promise<LeisureAdvisorOut> =>
    request<LeisureAdvisorOut>("/api/v1/ai/leisure-advisor", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  // Podcast Shows & Integrations (Apple Podcasts + Spotify)
  getPodcastShows: (
    view: "active" | "history" | "all" = "all"
  ): Promise<PodcastShowSummaryOut[]> =>
    request<PodcastShowSummaryOut[]>(
      `/api/v1/leisure/podcast-shows?view=${encodeURIComponent(view)}`
    ),

  getPodcastIntegrationsStatus: (): Promise<PodcastIntegrationsStatusOut> =>
    request<PodcastIntegrationsStatusOut>("/api/v1/integrations/podcasts/status"),

  updatePodcastSyncSettings: (
    payload: PodcastSyncSettingsUpdateIn
  ): Promise<PodcastIntegrationsStatusOut> =>
    request<PodcastIntegrationsStatusOut>(
      "/api/v1/integrations/podcasts/settings",
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      }
    ),

  rotateApplePodcastsToken: (): Promise<ApplePodcastsTokenRotateOut> =>
    request<ApplePodcastsTokenRotateOut>(
      "/api/v1/integrations/podcasts/apple/token/rotate",
      {
        method: "POST",
      }
    ),

  startSpotifyOAuth: (): Promise<SpotifyOAuthStartOut> =>
    request<SpotifyOAuthStartOut>("/api/v1/integrations/spotify/oauth/start"),

  syncSpotifyPodcasts: (ifStale = false): Promise<SpotifySyncOut> =>
    request<SpotifySyncOut>(
      `/api/v1/integrations/spotify/sync?if_stale=${ifStale ? "true" : "false"}`,
      {
        method: "POST",
      }
    ),

  disconnectSpotify: (): Promise<void> =>
    request<void>("/api/v1/integrations/spotify/disconnect", {
      method: "DELETE",
    }),

  // Remote MCP Server (Settings, PATs, OAuth Consent)
  getMcpSettings: (): Promise<McpSettingsOut> =>
    request<McpSettingsOut>("/api/v1/mcp/settings"),

  updateMcpSettings: (data: McpSettingsUpdateIn): Promise<McpSettingsOut> =>
    request<McpSettingsOut>("/api/v1/mcp/settings", {
      method: "PUT",
      body: JSON.stringify(data),
    }),

  createMcpToken: (data: McpTokenCreateIn): Promise<McpTokenCreateOut> =>
    request<McpTokenCreateOut>("/api/v1/mcp/tokens", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  revokeMcpToken: (tokenId: string): Promise<void> =>
    request<void>(`/api/v1/mcp/tokens/${tokenId}`, {
      method: "DELETE",
    }),

  revokeMcpClient: (clientId: string): Promise<void> =>
    request<void>(`/api/v1/mcp/clients/${encodeURIComponent(clientId)}`, {
      method: "DELETE",
    }),

  getMcpOAuthConsentInfo: (consentToken: string): Promise<OAuthConsentInfoOut> =>
    request<OAuthConsentInfoOut>(
      `/api/v1/mcp/oauth/consent-info?consent_token=${encodeURIComponent(consentToken)}`
    ),

  approveMcpOAuthConsent: (
    consentToken: string,
    scope?: McpScopeType
  ): Promise<OAuthConsentDecisionOut> =>
    request<OAuthConsentDecisionOut>("/api/v1/mcp/oauth/approve", {
      method: "POST",
      body: JSON.stringify({ consent_token: consentToken, scope }),
    }),

  denyMcpOAuthConsent: (
    consentToken: string
  ): Promise<OAuthConsentDecisionOut> =>
    request<OAuthConsentDecisionOut>("/api/v1/mcp/oauth/deny", {
      method: "POST",
      body: JSON.stringify({ consent_token: consentToken }),
    }),

  // Habits
  habits: {
    list: (params?: HabitQueryParams): Promise<HabitOut[]> =>
      request<HabitOut[]>(`/api/v1/habits${buildHabitQueryString(params)}`),

    today: (referenceDate?: string): Promise<HabitTodaySummaryOut> =>
      request<HabitTodaySummaryOut>(
        `/api/v1/habits/today${
          referenceDate
            ? `?reference_date=${encodeURIComponent(referenceDate)}`
            : ""
        }`
      ),

    get: (id: string, referenceDate?: string): Promise<HabitDetailOut> =>
      request<HabitDetailOut>(
        `/api/v1/habits/${id}${
          referenceDate
            ? `?reference_date=${encodeURIComponent(referenceDate)}`
            : ""
        }`
      ),

    create: (data: HabitCreate): Promise<HabitOut> =>
      request<HabitOut>("/api/v1/habits", {
        method: "POST",
        body: JSON.stringify(data),
      }),

    update: (id: string, data: HabitUpdate): Promise<HabitOut> =>
      request<HabitOut>(`/api/v1/habits/${id}`, {
        method: "PATCH",
        body: JSON.stringify(data),
      }),

    delete: (id: string): Promise<void> =>
      request<void>(`/api/v1/habits/${id}`, {
        method: "DELETE",
      }),

    history: (
      id: string,
      startDate?: string,
      endDate?: string
    ): Promise<HabitHistoryOut> => {
      const search = new URLSearchParams();
      if (startDate) search.set("start_date", startDate);
      if (endDate) search.set("end_date", endDate);
      const qs = search.toString();
      return request<HabitHistoryOut>(
        `/api/v1/habits/${id}/logs${qs ? `?${qs}` : ""}`
      );
    },

    log: (id: string, data: HabitLogCreate): Promise<HabitLogMutationOut> =>
      request<HabitLogMutationOut>(`/api/v1/habits/${id}/logs`, {
        method: "POST",
        body: JSON.stringify(data),
      }),

    deleteLog: (id: string, logId: string): Promise<void> =>
      request<void>(`/api/v1/habits/${id}/logs/${logId}`, {
        method: "DELETE",
      }),

    freeze: (
      id: string,
      data: HabitFreezeCreate = {}
    ): Promise<HabitLogMutationOut> =>
      request<HabitLogMutationOut>(`/api/v1/habits/${id}/freeze`, {
        method: "POST",
        body: JSON.stringify(data),
      }),

    createTask: (
      id: string,
      data: HabitCreateTaskRequest = {}
    ): Promise<TaskOut> =>
      request<TaskOut>(`/api/v1/habits/${id}/create-task`, {
        method: "POST",
        body: JSON.stringify(data),
      }),
  },

  // Apple Health (iOS)
  getHealthSummary: (days = 14): Promise<HealthSummaryOut> =>
    request<HealthSummaryOut>(`/api/v1/health/summary?days=${days}`),

  getHealthSettings: (): Promise<HealthSettingsOut> =>
    request<HealthSettingsOut>("/api/v1/health/settings"),

  updateHealthSettings: (
    data: HealthSettingsUpdate
  ): Promise<HealthSettingsOut> =>
    request<HealthSettingsOut>("/api/v1/health/settings", {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  // Wiki & Obsidian Notes
  wiki: {
    getTree: (): Promise<WikiTreeOut> =>
      request<WikiTreeOut>("/api/v1/wiki/tree"),

    getDailyToday: (): Promise<WikiNoteOut> =>
      request<WikiNoteOut>("/api/v1/wiki/daily/today", {
        method: "POST",
      }),

    getNote: (path: string): Promise<WikiNoteOut> =>
      request<WikiNoteOut>(
        `/api/v1/wiki/notes?path=${encodeURIComponent(path)}`
      ),

    createNote: (data: {
      path: string;
      content?: string;
    }): Promise<WikiNoteOut> =>
      request<WikiNoteOut>("/api/v1/wiki/notes", {
        method: "POST",
        body: JSON.stringify(data),
      }),

    saveNote: (data: {
      path: string;
      content: string;
      expected_etag?: string | null;
    }): Promise<WikiNoteOut> =>
      request<WikiNoteOut>("/api/v1/wiki/notes", {
        method: "PUT",
        body: JSON.stringify(data),
      }),

    moveNote: (data: {
      source_path: string;
      destination_path: string;
      update_wikilinks?: boolean;
    }): Promise<WikiNoteOut> =>
      request<WikiNoteOut>("/api/v1/wiki/notes/move", {
        method: "PATCH",
        body: JSON.stringify(data),
      }),

    deleteNote: (path: string): Promise<void> =>
      request<void>(`/api/v1/wiki/notes?path=${encodeURIComponent(path)}`, {
        method: "DELETE",
      }),

    createFolder: (data: { path: string }): Promise<WikiFolderOut> =>
      request<WikiFolderOut>("/api/v1/wiki/folders", {
        method: "POST",
        body: JSON.stringify(data),
      }),

    moveFolder: (data: {
      source_path: string;
      destination_path: string;
      update_wikilinks?: boolean;
    }): Promise<WikiFolderOut> =>
      request<WikiFolderOut>("/api/v1/wiki/folders/move", {
        method: "PATCH",
        body: JSON.stringify(data),
      }),

    deleteFolder: (path: string): Promise<void> =>
      request<void>(`/api/v1/wiki/folders?path=${encodeURIComponent(path)}`, {
        method: "DELETE",
      }),

    addEntityLink: (data: {
      note_path: string;
      entity_type: WikiEntityType;
      entity_id: string;
    }): Promise<WikiEntityLinkOut> =>
      request<WikiEntityLinkOut>("/api/v1/wiki/notes/links", {
        method: "POST",
        body: JSON.stringify(data),
      }),

    removeEntityLink: (linkId: string): Promise<void> =>
      request<void>(`/api/v1/wiki/notes/links/${encodeURIComponent(linkId)}`, {
        method: "DELETE",
      }),

    getLinksByEntity: (
      entityType: WikiEntityType,
      entityId: string
    ): Promise<WikiLinkedNoteOut[]> =>
      request<WikiLinkedNoteOut[]>(
        `/api/v1/wiki/links/by-entity?entity_type=${encodeURIComponent(
          entityType
        )}&entity_id=${encodeURIComponent(entityId)}`
      ),
  },
};
