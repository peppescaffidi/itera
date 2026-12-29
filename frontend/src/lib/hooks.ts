"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import type {
  AISettingsUpdateIn,
  AITestIn,
  AnnualPlanUpdateIn,
  CheckinIn,
  CoachingMode,
  FocusAdvisorRequestIn,
  GoalCoachDraftRequestIn,
  GoalCreateIn,
  GoalQueryParams,
  GoalUpdateIn,
  HabitCreate,
  HabitCreateTaskRequest,
  HabitFreezeCreate,
  HabitLogCreate,
  HabitQueryParams,
  HabitUpdate,
  HealthSettingsUpdate,
  LeisureAdvisorRequestIn,
  LeisureItemCreateIn,
  LeisureItemUpdateIn,
  LeisureProfileUpdateIn,
  LeisurePromoteTaskIn,
  LeisureQueryParams,
  LocationSettingsUpdateIn,
  McpSettingsUpdateIn,
  McpTokenCreateIn,
  PlaceCreateIn,
  PlaceUpdateIn,
  PodcastSyncSettingsUpdateIn,
  ProjectCreateIn,
  ProjectUpdateIn,
  QuarterlyReviewUpdateIn,
  QuarterUpdateIn,
  TaskCreateIn,
  TaskQueryParams,
  TaskUpdateIn,
  VisitResolveIn,
  WeeklyGoalPatchIn,
  WeeklyReviewUpdateIn,
  WikiEntityType,
} from "./types";

export const queryKeys = {
  areas: ["areas"] as const,
  taskCounts: ["tasks", "counts"] as const,
  tasks: (params?: TaskQueryParams) => ["tasks", "list", params ?? {}] as const,
  annualPlan: (year: number) => ["annual-plans", year] as const,
  annualPlanOnePager: (year: number) =>
    ["annual-plans", year, "one-pager"] as const,
  goals: (params?: GoalQueryParams) => ["goals", params ?? {}] as const,
  goalDetail: (id: string) => ["goals", "detail", id] as const,
  weeklyReviews: ["weekly-reviews"] as const,
  weeklyReviewSnapshot: (id: string) =>
    ["weekly-reviews", id, "snapshot"] as const,
  calendarStatus: ["calendar", "status"] as const,
  calendarEvents: (start: string, end: string) =>
    ["calendar", "events", start, end] as const,
  aiSettings: ["settings", "ai"] as const,
  aiChatHistory: (sessionId = "default") =>
    ["ai", "chat", sessionId] as const,
  places: (includeArchived = false) =>
    ["places", { includeArchived }] as const,
  locationSettings: ["locations", "settings"] as const,
  pendingVisits: ["locations", "visits", "pending"] as const,
  leisureItems: (params?: LeisureQueryParams) =>
    ["leisure", "items", params ?? {}] as const,
  leisureCounts: ["leisure", "counts"] as const,
  leisureProfile: ["leisure", "profile"] as const,
  podcastShows: (view: "active" | "history" | "all" = "all") =>
    ["podcast-shows", view] as const,
  podcastIntegrations: ["podcast-integrations"] as const,
  mcpSettings: ["mcp", "settings"] as const,
  habits: (params?: HabitQueryParams) => ["habits", params ?? {}] as const,
  habitsToday: (referenceDate?: string) =>
    ["habitsToday", referenceDate ?? null] as const,
  habitDetail: (id: string) => ["habitDetail", id] as const,
  habitHistory: (id: string, start?: string, end?: string) =>
    ["habitHistory", id, start ?? null, end ?? null] as const,
  healthSummary: (days = 14) => ["health", "summary", days] as const,
  healthSettings: ["health", "settings"] as const,
  wikiTree: ["wiki", "tree"] as const,
  wikiNote: (path: string) => ["wiki", "note", path] as const,
  wikiLinksByEntity: (entityType: WikiEntityType, entityId: string) =>
    ["wiki", "links-by-entity", entityType, entityId] as const,
};

export function useAreas() {
  return useQuery({
    queryKey: queryKeys.areas,
    queryFn: () => api.getAreas(),
  });
}

export function useTaskCounts() {
  return useQuery({
    queryKey: queryKeys.taskCounts,
    queryFn: () => api.getTaskCounts(),
  });
}

export function useTasks(params?: TaskQueryParams) {
  return useQuery({
    queryKey: queryKeys.tasks(params),
    queryFn: () => api.getTasks(params),
  });
}

export function useInvalidateGtd() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["tasks"] });
    qc.invalidateQueries({ queryKey: queryKeys.areas });
    qc.invalidateQueries({ queryKey: ["goals"] });
    qc.invalidateQueries({ queryKey: ["annual-plans"] });
    qc.invalidateQueries({ queryKey: ["weekly-reviews"] });
    qc.invalidateQueries({ queryKey: ["places"] });
    qc.invalidateQueries({ queryKey: queryKeys.pendingVisits });
    qc.invalidateQueries({ queryKey: ["leisure"] });
    qc.invalidateQueries({ queryKey: ["habits"] });
    qc.invalidateQueries({ queryKey: ["habitsToday"] });
    qc.invalidateQueries({ queryKey: ["habitDetail"] });
    qc.invalidateQueries({ queryKey: ["wiki", "note"] });
  };
}

export type QuickAddVariables =
  | string
  | { text: string; context?: import("./types").QuickAddContext };

export function useQuickAddTask() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: (vars: QuickAddVariables) =>
      typeof vars === "string"
        ? api.quickAddTask(vars)
        : api.quickAddTask(vars.text, vars.context),
    onSuccess: () => invalidate(),
  });
}

export function useCreateTask() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: (data: TaskCreateIn) => api.createTask(data),
    onSuccess: () => invalidate(),
  });
}

export function useUpdateTask() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: TaskUpdateIn }) =>
      api.updateTask(id, data),
    onSuccess: () => invalidate(),
  });
}

export function useCompleteTask() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: (id: string) => api.completeTask(id),
    onSuccess: () => invalidate(),
  });
}

export function useDeleteTask() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: (id: string) => api.deleteTask(id),
    onSuccess: () => invalidate(),
  });
}

export function useCreateProject() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: (data: ProjectCreateIn) => api.createProject(data),
    onSuccess: () => invalidate(),
  });
}

export function useUpdateProject() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: ProjectUpdateIn }) =>
      api.updateProject(id, data),
    onSuccess: () => invalidate(),
  });
}

export function useDeleteProject() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: (id: string) => api.deleteProject(id),
    onSuccess: () => invalidate(),
  });
}

// Milestone 1.2 Hooks

export function useAnnualPlan(year: number) {
  return useQuery({
    queryKey: queryKeys.annualPlan(year),
    queryFn: () => api.getAnnualPlan(year),
  });
}

export function useUpdateAnnualPlan(year: number) {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: (data: AnnualPlanUpdateIn) => api.updateAnnualPlan(year, data),
    onSuccess: () => invalidate(),
  });
}

export function useUpdateQuarter(year: number) {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: ({
      quarterNumber,
      data,
    }: {
      quarterNumber: number;
      data: QuarterUpdateIn;
    }) => api.updateQuarter(year, quarterNumber, data),
    onSuccess: () => invalidate(),
  });
}

export function useUpdateQuarterlyReview(year: number) {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: ({
      quarterNumber,
      data,
    }: {
      quarterNumber: number;
      data: QuarterlyReviewUpdateIn;
    }) => api.updateQuarterlyReview(year, quarterNumber, data),
    onSuccess: () => invalidate(),
  });
}

export function useAnnualPlanOnePager(year: number, enabled = true) {
  return useQuery({
    queryKey: queryKeys.annualPlanOnePager(year),
    queryFn: () => api.getAnnualPlanOnePager(year),
    enabled,
  });
}

export function useGoals(params?: GoalQueryParams) {
  return useQuery({
    queryKey: queryKeys.goals(params),
    queryFn: () => api.getGoals(params),
  });
}

export function useGoalDetail(id: string | null) {
  return useQuery({
    queryKey: queryKeys.goalDetail(id ?? ""),
    queryFn: () => api.getGoalDetail(id!),
    enabled: Boolean(id),
  });
}

export function useCreateGoal() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: (data: GoalCreateIn) => api.createGoal(data),
    onSuccess: () => invalidate(),
  });
}

export function useUpdateGoal() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: GoalUpdateIn }) =>
      api.updateGoal(id, data),
    onSuccess: () => invalidate(),
  });
}

export function useDeleteGoal() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: (id: string) => api.deleteGoal(id),
    onSuccess: () => invalidate(),
  });
}

export function useReorderGoals() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: (goalIds: string[]) => api.reorderGoals(goalIds),
    onSuccess: () => invalidate(),
  });
}

export function useLinkSmartActionToTask() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: ({
      goalId,
      actionId,
      taskId,
    }: {
      goalId: string;
      actionId: string;
      taskId?: string | null;
    }) => api.linkSmartActionToTask(goalId, actionId, taskId),
    onSuccess: () => invalidate(),
  });
}

export function useWeeklyReviews() {
  return useQuery({
    queryKey: queryKeys.weeklyReviews,
    queryFn: () => api.getWeeklyReviews(),
  });
}

export function useWeeklyReviewSnapshot(id: string | undefined) {
  return useQuery({
    queryKey: queryKeys.weeklyReviewSnapshot(id ?? ""),
    queryFn: () => api.getWeeklyReviewSnapshot(id!),
    enabled: Boolean(id),
  });
}

export function useUpdateWeeklyReview() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: WeeklyReviewUpdateIn }) =>
      api.updateWeeklyReview(id, data),
    onSuccess: (_data, variables) => {
      qc.invalidateQueries({ queryKey: queryKeys.weeklyReviews });
      qc.invalidateQueries({
        queryKey: queryKeys.weeklyReviewSnapshot(variables.id),
      });
    },
  });
}

export function useCompleteWeeklyReview() {
  const qc = useQueryClient();
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: (id: string) => api.completeWeeklyReview(id),
    onSuccess: (_data, id) => {
      invalidate();
      qc.invalidateQueries({ queryKey: queryKeys.weeklyReviews });
      qc.invalidateQueries({
        queryKey: queryKeys.weeklyReviewSnapshot(id),
      });
    },
  });
}

export function usePatchWeeklyReviewGoal(snapshotReviewId?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      reviewId,
      goalId,
      data,
    }: {
      reviewId: string;
      goalId: string;
      data: WeeklyGoalPatchIn;
    }) => api.patchWeeklyReviewGoal(reviewId, goalId, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.weeklyReviews });
      if (snapshotReviewId) {
        qc.invalidateQueries({
          queryKey: queryKeys.weeklyReviewSnapshot(snapshotReviewId),
        });
      }
    },
  });
}

export function useOpenWeeklyReviewByDate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (referenceDate?: string) =>
      api.getCurrentWeeklyReview(referenceDate),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.weeklyReviews });
    },
  });
}

// Milestone 1.3 Hooks

export function useCalendarStatus() {
  return useQuery({
    queryKey: queryKeys.calendarStatus,
    queryFn: () => api.getCalendarStatus(),
  });
}

export function useCalendarEvents(startDate: string, endDate: string) {
  return useQuery({
    queryKey: queryKeys.calendarEvents(startDate, endDate),
    queryFn: () => api.getCalendarEvents(startDate, endDate),
  });
}

export function useSyncCalendar() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.syncCalendar(),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["calendar"] });
    },
  });
}

export function useUpdateSelectedCalendars() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (ids: string[]) => api.updateSelectedCalendars(ids),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["calendar"] });
    },
  });
}

export function useDisconnectCalendar() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.disconnectCalendar(),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["calendar"] });
    },
  });
}

export function useAISettings() {
  return useQuery({
    queryKey: queryKeys.aiSettings,
    queryFn: () => api.getAISettings(),
  });
}

export function useUpdateAISettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: AISettingsUpdateIn) => api.updateAISettings(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.aiSettings });
    },
  });
}

export function useTestAISettings() {
  return useMutation({
    mutationFn: (data: AITestIn) => api.testAISettings(data),
  });
}

export function useFocusAdvisor() {
  return useMutation({
    mutationFn: (data: FocusAdvisorRequestIn) => api.askFocusAdvisor(data),
  });
}

export function useWeeklyReviewCopilot() {
  return useMutation({
    mutationFn: (reviewId: string) =>
      api.generateWeeklyReviewCopilot(reviewId),
  });
}

export function useAIChatHistory(sessionId = "default", enabled = true) {
  return useQuery({
    queryKey: queryKeys.aiChatHistory(sessionId),
    queryFn: () => api.getAIChatHistory(sessionId),
    enabled,
  });
}

export function useSendAIChat(
  sessionId = "default",
  coachingOptions?: {
    coaching_mode?: CoachingMode | null;
    year?: number | null;
    quarter_number?: number | null;
  }
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (message: string) =>
      coachingOptions
        ? api.sendAIChatMessage(message, sessionId, coachingOptions)
        : api.sendAIChatMessage(message, sessionId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.aiChatHistory(sessionId) });
    },
  });
}

export function useGoalCoachDraft() {
  return useMutation({
    mutationFn: (data: GoalCoachDraftRequestIn) =>
      api.generateGoalCoachDraft(data),
  });
}

export function useClearAIChat(sessionId = "default") {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.clearAIChatHistory(sessionId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.aiChatHistory(sessionId) });
    },
  });
}

// Places & Location Tracking Hooks

export function usePlaces(includeArchived = false) {
  return useQuery({
    queryKey: queryKeys.places(includeArchived),
    queryFn: () => api.getPlaces(includeArchived),
  });
}

export function useCreatePlace() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: (data: PlaceCreateIn) => api.createPlace(data),
    onSuccess: () => invalidate(),
  });
}

export function useUpdatePlace() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: PlaceUpdateIn }) =>
      api.updatePlace(id, data),
    onSuccess: () => invalidate(),
  });
}

export function useDeletePlace() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: (id: string) => api.deletePlace(id),
    onSuccess: () => invalidate(),
  });
}

export function useLocationSettings() {
  return useQuery({
    queryKey: queryKeys.locationSettings,
    queryFn: () => api.getLocationSettings(),
  });
}

export function useUpdateLocationSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: LocationSettingsUpdateIn) =>
      api.updateLocationSettings(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.locationSettings });
    },
  });
}

export function useRotateLocationWebhookToken() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.rotateLocationWebhookToken(),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.locationSettings });
    },
  });
}

export function usePendingVisits() {
  return useQuery({
    queryKey: queryKeys.pendingVisits,
    queryFn: () => api.getPendingVisits(),
    refetchOnWindowFocus: true,
  });
}

export function useResolveVisit() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: ({
      visitId,
      data,
    }: {
      visitId: string;
      data: VisitResolveIn;
    }) => api.resolveVisit(visitId, data),
    onSuccess: () => invalidate(),
  });
}

export function useImportTimeline() {
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: ({ jsonText, days = 7 }: { jsonText: string; days?: number }) =>
      api.importTimelineJson(jsonText, days),
    onSuccess: () => invalidate(),
  });
}

export function useCheckinLocation() {
  const qc = useQueryClient();
  const invalidate = useInvalidateGtd();
  return useMutation({
    mutationFn: (data: CheckinIn) => api.checkinLocation(data),
    onSuccess: () => {
      invalidate();
      qc.invalidateQueries({ queryKey: queryKeys.locationSettings });
    },
  });
}

// Tempo libero (Leisure Library & Evening AI Advisor) Hooks

export function useLeisureItems(params?: LeisureQueryParams) {
  return useQuery({
    queryKey: queryKeys.leisureItems(params),
    queryFn: () => api.getLeisureItems(params),
  });
}

export function useLeisureCounts() {
  return useQuery({
    queryKey: queryKeys.leisureCounts,
    queryFn: () => api.getLeisureCounts(),
  });
}

export function useCreateLeisureItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: LeisureItemCreateIn) => api.createLeisureItem(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["leisure"] });
      qc.invalidateQueries({ queryKey: ["podcast-shows"] });
    },
  });
}

export function useUpdateLeisureItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: LeisureItemUpdateIn }) =>
      api.updateLeisureItem(id, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["leisure"] });
      qc.invalidateQueries({ queryKey: ["podcast-shows"] });
    },
  });
}

export function useDeleteLeisureItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.deleteLeisureItem(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["leisure"] });
      qc.invalidateQueries({ queryKey: ["podcast-shows"] });
    },
  });
}

export function usePromoteLeisureToTask() {
  const qc = useQueryClient();
  const invalidateGtd = useInvalidateGtd();
  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: string;
      data?: LeisurePromoteTaskIn;
    }) => api.promoteLeisureToTask(id, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["leisure"] });
      invalidateGtd();
    },
  });
}

export function useLeisureProfile(enabled = true) {
  return useQuery({
    queryKey: queryKeys.leisureProfile,
    queryFn: () => api.getLeisureProfile(),
    enabled,
  });
}

export function useUpdateLeisureProfile() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: LeisureProfileUpdateIn) => api.updateLeisureProfile(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.leisureProfile });
    },
  });
}

export function useLeisureAdvisor() {
  return useMutation({
    mutationFn: (data: LeisureAdvisorRequestIn = {}) =>
      api.askLeisureAdvisor(data),
  });
}

export function useApproveLeisureItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.approveLeisureItem(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["leisure"] });
      qc.invalidateQueries({ queryKey: ["podcast-shows"] });
    },
  });
}

export function useRejectLeisureItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.rejectLeisureItem(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["leisure"] });
      qc.invalidateQueries({ queryKey: ["podcast-shows"] });
    },
  });
}

// Podcast Shows & Integrations Hooks

export function usePodcastShows(
  view: "active" | "history" | "all" = "all",
  enabled = true
) {
  return useQuery({
    queryKey: queryKeys.podcastShows(view),
    queryFn: () => api.getPodcastShows(view),
    enabled,
  });
}

export function usePodcastIntegrationsStatus(enabled = true) {
  return useQuery({
    queryKey: queryKeys.podcastIntegrations,
    queryFn: () => api.getPodcastIntegrationsStatus(),
    enabled,
  });
}

export function useUpdatePodcastSyncSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: PodcastSyncSettingsUpdateIn) =>
      api.updatePodcastSyncSettings(payload),
    onSuccess: (updated) => {
      qc.setQueryData(queryKeys.podcastIntegrations, updated);
      qc.invalidateQueries({ queryKey: queryKeys.podcastIntegrations });
    },
  });
}

export function useRotateApplePodcastsToken() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.rotateApplePodcastsToken(),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.podcastIntegrations });
    },
  });
}

export function useSyncSpotifyPodcasts() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (ifStale?: boolean) =>
      api.syncSpotifyPodcasts(ifStale ?? false),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["podcast-integrations"] });
      if (res.synced) {
        qc.invalidateQueries({ queryKey: ["leisure"] });
        qc.invalidateQueries({ queryKey: ["podcast-shows"] });
      }
    },
  });
}

export function useDisconnectSpotify() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.disconnectSpotify(),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["podcast-integrations"] });
    },
  });
}

// Remote MCP Server Hooks

export function useMcpSettings() {
  return useQuery({
    queryKey: queryKeys.mcpSettings,
    queryFn: () => api.getMcpSettings(),
  });
}

export function useUpdateMcpSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: McpSettingsUpdateIn) => api.updateMcpSettings(data),
    onSuccess: (updated) => {
      qc.setQueryData(queryKeys.mcpSettings, updated);
    },
  });
}

export function useCreateMcpToken() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: McpTokenCreateIn) => api.createMcpToken(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.mcpSettings });
    },
  });
}

export function useRevokeMcpToken() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (tokenId: string) => api.revokeMcpToken(tokenId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.mcpSettings });
    },
  });
}

export function useRevokeMcpClient() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (clientId: string) => api.revokeMcpClient(clientId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.mcpSettings });
    },
  });
}

// Habit Tracker Hooks

function invalidateHabitQueries(
  qc: ReturnType<typeof useQueryClient>,
  habitId?: string
) {
  qc.invalidateQueries({ queryKey: ["habits"] });
  qc.invalidateQueries({ queryKey: ["habitsToday"] });
  qc.invalidateQueries({ queryKey: ["weekly-reviews"] });
  if (habitId) {
    qc.invalidateQueries({ queryKey: queryKeys.habitDetail(habitId) });
    qc.invalidateQueries({ queryKey: ["habitHistory", habitId] });
  } else {
    qc.invalidateQueries({ queryKey: ["habitDetail"] });
    qc.invalidateQueries({ queryKey: ["habitHistory"] });
  }
}

export function useHabits(params?: HabitQueryParams, enabled = true) {
  return useQuery({
    queryKey: queryKeys.habits(params),
    queryFn: () => api.habits.list(params),
    enabled,
  });
}

export function useHabitsToday(referenceDate?: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.habitsToday(referenceDate),
    queryFn: () => api.habits.today(referenceDate),
    enabled,
  });
}

export function useHabitDetail(
  id: string | null | undefined,
  referenceDate?: string
) {
  return useQuery({
    queryKey: queryKeys.habitDetail(id ?? ""),
    queryFn: () => api.habits.get(id!, referenceDate),
    enabled: Boolean(id),
  });
}

export function useHabitHistory(
  id: string | null | undefined,
  startDate?: string,
  endDate?: string
) {
  return useQuery({
    queryKey: queryKeys.habitHistory(id ?? "", startDate, endDate),
    queryFn: () => api.habits.history(id!, startDate, endDate),
    enabled: Boolean(id),
  });
}

export function useCreateHabit() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: HabitCreate) => api.habits.create(data),
    onSuccess: () => invalidateHabitQueries(qc),
  });
}

export function useUpdateHabit() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: HabitUpdate }) =>
      api.habits.update(id, data),
    onSuccess: (_, { id }) => invalidateHabitQueries(qc, id),
  });
}

export function useDeleteHabit() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.habits.delete(id),
    onSuccess: (_, id) => invalidateHabitQueries(qc, id),
  });
}

export function useLogHabit() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: HabitLogCreate }) =>
      api.habits.log(id, data),
    onSuccess: (_, { id }) => invalidateHabitQueries(qc, id),
  });
}

export function useDeleteHabitLog() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ habitId, logId }: { habitId: string; logId: string }) =>
      api.habits.deleteLog(habitId, logId),
    onSuccess: (_, { habitId }) => invalidateHabitQueries(qc, habitId),
  });
}

export function useFreezeHabit() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: string;
      data?: HabitFreezeCreate;
    }) => api.habits.freeze(id, data ?? {}),
    onSuccess: (_, { id }) => invalidateHabitQueries(qc, id),
  });
}

export function useCreateHabitTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: string;
      data?: HabitCreateTaskRequest;
    }) => api.habits.createTask(id, data ?? {}),
    onSuccess: (_, { id }) => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["taskCounts"] });
      qc.invalidateQueries({ queryKey: ["areas"] });
      qc.invalidateQueries({ queryKey: ["habits"] });
      qc.invalidateQueries({ queryKey: ["habitsToday"] });
      qc.invalidateQueries({ queryKey: ["habitDetail"] });
      qc.invalidateQueries({ queryKey: queryKeys.habitDetail(id) });
    },
  });
}

// Apple Health (iOS) Hooks

export function useHealthSummary(days = 14) {
  return useQuery({
    queryKey: queryKeys.healthSummary(days),
    queryFn: () => api.getHealthSummary(days),
  });
}

export function useHealthSettings() {
  return useQuery({
    queryKey: queryKeys.healthSettings,
    queryFn: () => api.getHealthSettings(),
  });
}

export function useUpdateHealthSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: HealthSettingsUpdate) => api.updateHealthSettings(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["health"] });
    },
  });
}

// Wiki & Obsidian Notes Hooks

export function useWikiTree() {
  return useQuery({
    queryKey: queryKeys.wikiTree,
    queryFn: () => api.wiki.getTree(),
  });
}

export function useWikiNote(path: string | null) {
  return useQuery({
    queryKey: queryKeys.wikiNote(path ?? ""),
    queryFn: () => api.wiki.getNote(path!),
    enabled: Boolean(path),
  });
}

export function useWikiDailyToday() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.wiki.getDailyToday(),
    onSuccess: (note) => {
      qc.setQueryData(queryKeys.wikiNote(note.path), note);
      qc.invalidateQueries({ queryKey: queryKeys.wikiTree });
    },
  });
}

export function useCreateWikiNote() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: { path: string; content?: string }) =>
      api.wiki.createNote(data),
    onSuccess: (note) => {
      qc.setQueryData(queryKeys.wikiNote(note.path), note);
      qc.invalidateQueries({ queryKey: queryKeys.wikiTree });
    },
  });
}

export function useSaveWikiNote() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: {
      path: string;
      content: string;
      expected_etag?: string | null;
    }) => api.wiki.saveNote(data),
    onSuccess: (note) => {
      qc.setQueryData(queryKeys.wikiNote(note.path), note);
      qc.invalidateQueries({ queryKey: queryKeys.wikiTree });
      if (note.toggled_task_ids && note.toggled_task_ids.length > 0) {
        qc.invalidateQueries({ queryKey: ["tasks"] });
        qc.invalidateQueries({ queryKey: queryKeys.taskCounts });
        qc.invalidateQueries({ queryKey: ["habitsToday"] });
      }
    },
  });
}

export function useMoveWikiNote() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: {
      source_path: string;
      destination_path: string;
      update_wikilinks?: boolean;
    }) => api.wiki.moveNote(data),
    onSuccess: (note, vars) => {
      qc.removeQueries({ queryKey: queryKeys.wikiNote(vars.source_path) });
      qc.setQueryData(queryKeys.wikiNote(note.path), note);
      qc.invalidateQueries({ queryKey: queryKeys.wikiTree });
      qc.invalidateQueries({ queryKey: ["wiki", "note"] });
      qc.invalidateQueries({ queryKey: ["wiki", "links-by-entity"] });
    },
  });
}

export function useDeleteWikiNote() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (path: string) => api.wiki.deleteNote(path),
    onSuccess: (_, path) => {
      qc.removeQueries({ queryKey: queryKeys.wikiNote(path) });
      qc.invalidateQueries({ queryKey: queryKeys.wikiTree });
      qc.invalidateQueries({ queryKey: ["wiki", "links-by-entity"] });
    },
  });
}

export function useCreateWikiFolder() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: { path: string }) => api.wiki.createFolder(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.wikiTree });
    },
  });
}

export function useMoveWikiFolder() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: {
      source_path: string;
      destination_path: string;
      update_wikilinks?: boolean;
    }) => api.wiki.moveFolder(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.wikiTree });
      qc.invalidateQueries({ queryKey: ["wiki", "note"] });
      qc.invalidateQueries({ queryKey: ["wiki", "links-by-entity"] });
    },
  });
}

export function useDeleteWikiFolder() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (path: string) => api.wiki.deleteFolder(path),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.wikiTree });
      qc.invalidateQueries({ queryKey: ["wiki", "note"] });
      qc.invalidateQueries({ queryKey: ["wiki", "links-by-entity"] });
    },
  });
}

export function useAddWikiEntityLink() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: {
      note_path: string;
      entity_type: WikiEntityType;
      entity_id: string;
    }) => api.wiki.addEntityLink(data),
    onSuccess: (_, vars) => {
      qc.invalidateQueries({ queryKey: queryKeys.wikiNote(vars.note_path) });
      qc.invalidateQueries({
        queryKey: queryKeys.wikiLinksByEntity(vars.entity_type, vars.entity_id),
      });
    },
  });
}

export function useRemoveWikiEntityLink() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ linkId }: { linkId: string; notePath?: string }) =>
      api.wiki.removeEntityLink(linkId),
    onSuccess: (_, vars) => {
      if (vars.notePath) {
        qc.invalidateQueries({ queryKey: queryKeys.wikiNote(vars.notePath) });
      } else {
        qc.invalidateQueries({ queryKey: ["wiki", "note"] });
      }
      qc.invalidateQueries({ queryKey: ["wiki", "links-by-entity"] });
    },
  });
}

export function useWikiLinksByEntity(
  entityType: WikiEntityType,
  entityId: string | null | undefined,
  enabled = true
) {
  return useQuery({
    queryKey: queryKeys.wikiLinksByEntity(entityType, entityId ?? ""),
    queryFn: () => api.wiki.getLinksByEntity(entityType, entityId!),
    enabled: enabled && Boolean(entityId),
  });
}
