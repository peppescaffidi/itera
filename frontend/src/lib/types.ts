export type TaskStatus =
  | "inbox"
  | "active"
  | "waiting_for"
  | "someday_maybe"
  | "done"
  | "archived";

export type Priority = 1 | 2 | 3 | 4;

export type RecurrenceFrequency =
  | "daily"
  | "weekdays"
  | "weekends"
  | "weekly"
  | "monthly"
  | "yearly";

export interface RecurrenceRule {
  frequency: RecurrenceFrequency;
  interval: number;
  weekdays?: number[] | null;       // 0=Mon .. 6=Sun
  day_of_month?: number | null;     // 1..31
  month_of_year?: number | null;    // 1..12
  ordinal?: number | null;          // 1, 2, 3, 4, or -1 (ultimo)
  ordinal_weekday?: number | null;  // 0..6, or null with ordinal=-1 for ultimo giorno
  end_date?: string | null;         // "YYYY-MM-DD"
  max_occurrences?: number | null;
  label?: string | null;
}

export interface ProjectNode {
  id: string;
  area_id: string;
  parent_id: string | null;
  goal_id: string | null;
  goal_title?: string | null;
  name: string;
  color: string | null;
  is_archived: boolean;
  sort_order: number;
  task_count: number;
  subprojects: ProjectNode[];
}

export interface AreaWithProjects {
  id: string;
  name: string;
  slug: string;
  icon: string | null;
  color: string | null;
  sort_order: number;
  task_count: number;
  projects: ProjectNode[];
}

export interface TaskCounts {
  inbox: number;
  today: number;
  overdue: number;
  upcoming: number;
  waiting_for: number;
  someday_maybe: number;
  geolocated_open?: number;
  pending_visits?: number;
}

export interface TaskOut {
  id: string;
  title: string;
  description: string | null;
  status: TaskStatus;
  priority: Priority;
  due_date: string | null;
  due_time: string | null;
  estimated_minutes: number | null;
  area_id: string | null;
  project_id: string | null;
  goal_id: string | null;
  area_name: string | null;
  project_name: string | null;
  goal_title?: string | null;
  habit_id?: string | null;
  habit_title?: string | null;
  habit_color?: string | null;
  habit_icon?: string | null;
  place_id?: string | null;
  location_name?: string | null;
  location_address?: string | null;
  location_lat?: number | null;
  location_lng?: number | null;
  location_radius_meters?: number | null;
  location_monogram?: string | null;
  place?: PlaceSummaryOut | null;
  resolved_location?: ResolvedLocationOut | null;
  postpone_count: number;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  recurrence_rule?: RecurrenceRule | null;
  recurrence_parent_id?: string | null;
  recurrence_occurrence_index?: number;
  obsolete_next_task_id?: string | null;
}

export interface ParsePreviewOut {
  title: string;
  priority: Priority;
  due_date: string | null;
  due_time: string | null;
  estimated_minutes: number | null;
  status: TaskStatus;
  area_id: string | null;
  area_name: string | null;
  project_id: string | null;
  project_name: string | null;
  place_id?: string | null;
  place_name?: string | null;
  place_monogram?: string | null;
  warnings: string[];
  recurrence_rule?: RecurrenceRule | null;
}

export interface QuickAddContext {
  default_area_id?: string;
  default_project_id?: string;
  default_status?: TaskStatus;
  default_due_date?: string;
}

export interface QuickAddOut {
  task: TaskOut;
  warnings: string[];
}

export interface TaskCreateIn {
  title: string;
  description?: string | null;
  status?: TaskStatus;
  priority?: Priority;
  due_date?: string | null;
  due_time?: string | null;
  estimated_minutes?: number | null;
  area_id?: string | null;
  project_id?: string | null;
  goal_id?: string | null;
  habit_id?: string | null;
  recurrence_rule?: RecurrenceRule | null;
  place_id?: string | null;
  location_name?: string | null;
  location_address?: string | null;
  location_lat?: number | null;
  location_lng?: number | null;
  location_radius_meters?: number | null;
  location_monogram?: string | null;
}

export interface TaskUpdateIn {
  title?: string;
  description?: string | null;
  status?: TaskStatus;
  priority?: Priority;
  due_date?: string | null;
  due_time?: string | null;
  estimated_minutes?: number | null;
  area_id?: string | null;
  project_id?: string | null;
  goal_id?: string | null;
  habit_id?: string | null;
  recurrence_rule?: RecurrenceRule | null;
  place_id?: string | null;
  location_name?: string | null;
  location_address?: string | null;
  location_lat?: number | null;
  location_lng?: number | null;
  location_radius_meters?: number | null;
  location_monogram?: string | null;
}

export interface ProjectCreateIn {
  name: string;
  area_id: string;
  parent_id?: string | null;
  goal_id?: string | null;
  color?: string | null;
}

export interface ProjectUpdateIn {
  name?: string;
  area_id?: string;
  parent_id?: string | null;
  goal_id?: string | null;
  color?: string | null;
  is_archived?: boolean;
}

export type TaskView =
  | "inbox"
  | "today"
  | "overdue"
  | "upcoming"
  | "waiting_for"
  | "someday_maybe"
  | "completed"
  | "unscheduled"
  | "all";

export interface TaskQueryParams {
  view?: TaskView;
  area_id?: string;
  project_id?: string;
  priority?: Priority;
  q?: string;
  start_date?: string;
  end_date?: string;
  has_location?: boolean;
  place_id?: string;
  habit_id?: string | null;
}

// Milestone 1.2: Annual Plans, Quarters, Goals & Weekly Reviews

export interface RetrospectiveData {
  work: string;
  relationships_personal: string;
  health: string;
  finances: string;
  other: string;
}

export interface WishItem {
  id: string;
  text: string;
  motivation: number;
  plus_one?: string | null;
}

export interface RetrospectiveAreaEntry {
  rating?: number | null;
  went_well?: string | null;
  went_wrong?: string | null;
  lesson?: string | null;
}

export interface ObstacleItem {
  id: string;
  title: string;
  trigger?: string | null;
  countermeasure?: string | null;
  tool?: string | null;
}

export interface AntiFailureDayItem {
  day: number;
  respected?: boolean | null;
  note?: string | null;
}

export interface AntiFailureRule {
  rule: string;
  start_date?: string | null;
  days: AntiFailureDayItem[];
}

export interface NonNegotiableHabitSummary {
  id: string;
  title: string;
  current_streak: number;
  adherence_30d: number;
  today_status: string;
}

export interface NonNegotiableItem {
  id: string;
  rule: string;
  area_id?: string | null;
  reason?: string | null;
  habit_id?: string | null;
  habit_summary?: NonNegotiableHabitSummary | null;
}

export interface AnnualGuidelines {
  work?: string | null;
  emotional?: string | null;
  finances?: string | null;
  health?: string | null;
}

export interface MicroGoalItem {
  id: string;
  text: string;
  metric?: string | null;
  completed: boolean;
}

export interface QuarterlyGoalAssessment {
  goal_id: string;
  outcome: "achieved" | "partial" | "missed";
  obstacles?: string | null;
  next_action?: string | null;
  moved_to_quarter?: number | null;
  moved_to_someday?: boolean;
}

export interface QuarterlyReviewData {
  status: "draft" | "completed";
  completed_at?: string | null;
  free_writing?: string | null;
  goal_assessments: QuarterlyGoalAssessment[];
  wins: string[];
  challenges: string[];
  feelings_and_title_check?: string | null;
  mentors_and_vision?: string | null;
}

export interface QuarterlyReviewUpdateIn extends QuarterlyReviewData {
  apply_goal_moves?: boolean;
}

export interface QuarterOut {
  id: string;
  annual_plan_id: string;
  quarter_number: number;
  theme: string | null;
  notes: string | null;
  primary_goal_id?: string | null;
  micro_goals?: MicroGoalItem[];
  weekly_hours_budget?: number | null;
  review_date?: string | null;
  quarterly_review?: QuarterlyReviewData | null;
  total_smart_hours?: number;
  weekly_hours_needed?: number;
  goals_count?: number;
}

export interface QuarterUpdateIn {
  theme?: string | null;
  notes?: string | null;
  primary_goal_id?: string | null;
  micro_goals?: MicroGoalItem[] | null;
  weekly_hours_budget?: number | null;
  review_date?: string | null;
}

export type GoalType = "milestone" | "habit";
export type GoalStatus =
  | "active"
  | "completed"
  | "partial"
  | "failed"
  | "paused"
  | "someday";

export interface SmartActionItem {
  id: string;
  text: string;
  completed: boolean;
  due_date?: string | null;
  estimated_hours?: number | null;
  is_specific_measurable?: boolean | null;
  is_realistic?: boolean | null;
  linked_task_id?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface GoalOut {
  id: string;
  annual_plan_id: string;
  quarter_id: string | null;
  quarter_number: number | null;
  area_id: string | null;
  area_name: string | null;
  title: string;
  description: string | null;
  expected_outcome: string | null;
  outcome_notes: string | null;
  goal_type: GoalType;
  priority_order: number;
  is_domino?: boolean;
  target_value: number | null;
  current_value: number;
  unit: string | null;
  deadline: string | null;
  smart_actions: SmartActionItem[];
  status: GoalStatus;
  linked_projects_count: number;
  linked_tasks_count: number;
  completed_tasks_count: number;
  created_at: string;
  updated_at: string;
}

export interface GoalLinkedProjectOut {
  id: string;
  name: string;
  area_id: string | null;
  area_name: string | null;
  area_slug: string | null;
  status: string;
  tasks_total: number;
  tasks_done: number;
}

export interface GoalLinkedHabitOut {
  id: string;
  title: string;
  status: string;
  frequency_type: string;
  current_streak: number;
}

export interface GoalLinkedLeisureOut {
  id: string;
  title: string;
  category: string;
  status: string;
  creator: string | null;
  rating: number | null;
}

export interface GoalDetailOut extends GoalOut {
  linked_projects: GoalLinkedProjectOut[];
  linked_tasks: TaskOut[];
  linked_habits: GoalLinkedHabitOut[];
  linked_leisure_items: GoalLinkedLeisureOut[];
}

export interface GoalCreateIn {
  year?: number;
  annual_plan_id?: string;
  quarter_id?: string | null;
  area_id?: string | null;
  title: string;
  description?: string | null;
  expected_outcome?: string | null;
  outcome_notes?: string | null;
  goal_type?: GoalType;
  priority_order?: number;
  is_domino?: boolean;
  target_value?: number | null;
  current_value?: number;
  unit?: string | null;
  deadline?: string | null;
  smart_actions?: SmartActionItem[];
  status?: GoalStatus;
}

export interface GoalUpdateIn {
  quarter_id?: string | null;
  area_id?: string | null;
  title?: string;
  description?: string | null;
  expected_outcome?: string | null;
  outcome_notes?: string | null;
  goal_type?: GoalType;
  priority_order?: number;
  is_domino?: boolean;
  target_value?: number | null;
  current_value?: number;
  unit?: string | null;
  deadline?: string | null;
  smart_actions?: SmartActionItem[];
  status?: GoalStatus;
}

export interface SmartActionLinkTaskOut {
  goal: GoalDetailOut;
  task: TaskOut;
}

export interface GoalQueryParams {
  year?: number;
  quarter_id?: string;
  area_id?: string;
  goal_type?: GoalType;
  status?: GoalStatus;
}

export interface AnnualPlanOut {
  id: string;
  year: number;
  vision_3_5y: string | null;
  retrospective: RetrospectiveData | Record<string, string>;
  money_no_object: string | null;
  principles: string | null;
  mission: string | null;
  year_title: string | null;
  wishes?: WishItem[];
  retrospective_areas?: Record<string, RetrospectiveAreaEntry>;
  top_lessons?: string[];
  obstacles?: ObstacleItem[];
  anti_failure_rule?: AntiFailureRule | null;
  principles_list?: string[];
  non_negotiables?: NonNegotiableItem[];
  guidelines?: AnnualGuidelines;
  quarters: QuarterOut[];
  goals: GoalOut[];
  created_at: string;
  updated_at: string;
}

export interface AnnualPlanUpdateIn {
  vision_3_5y?: string | null;
  retrospective?: Partial<RetrospectiveData> | Record<string, string>;
  money_no_object?: string | null;
  principles?: string | null;
  mission?: string | null;
  year_title?: string | null;
  wishes?: WishItem[];
  retrospective_areas?: Record<string, RetrospectiveAreaEntry>;
  top_lessons?: string[];
  obstacles?: ObstacleItem[];
  anti_failure_rule?: AntiFailureRule | null;
  principles_list?: string[];
  non_negotiables?: NonNegotiableItem[];
  guidelines?: AnnualGuidelines;
}

export interface OnePagerChecklistItem {
  key: string;
  label: string;
  done: boolean;
  missing_detail?: string | null;
}

export interface OnePagerQuarterActionItem {
  goal_id: string;
  goal_title: string;
  is_domino: boolean;
  action: SmartActionItem;
}

export interface OnePagerOut {
  year: number;
  year_title: string | null;
  mission: string | null;
  vision_3_5y: string | null;
  money_no_object: string | null;
  quarters: QuarterOut[];
  active_quarter_number: number;
  domino_goal: GoalOut | null;
  goals: GoalOut[];
  someday_goals: GoalOut[];
  active_quarter_actions: OnePagerQuarterActionItem[];
  top_lessons: string[];
  obstacles: ObstacleItem[];
  anti_failure_rule: AntiFailureRule | null;
  principles_list: string[];
  non_negotiables: NonNegotiableItem[];
  guidelines: AnnualGuidelines;
  if_plan_fails: Record<string, unknown>;
  readiness_checklist: OnePagerChecklistItem[];
  learnn_ai_prompt: string;
  markdown: string;
}

export type WeeklyReviewStatus = "in_progress" | "completed";

export interface WeeklyReviewChecklistState {
  email_reviewed: boolean;
  brain_dump_done: boolean;
  overdue_reviewed: boolean;
  inbox_planned: boolean;
  today_reviewed: boolean;
  week_reviewed: boolean;
  unscheduled_home_reviewed: boolean;
  unscheduled_projects_reviewed: boolean;
  waiting_for_reviewed: boolean;
  someday_maybe_reviewed: boolean;
  annual_goals_reviewed: boolean;
}

export interface WeeklyGoalItem {
  id: string;
  text: string;
  completed: boolean;
  notes?: string | null;
}

export interface WeeklyGoalPatchIn {
  completed?: boolean;
  notes?: string | null;
}

export interface WeeklyReviewOut {
  id: string;
  week_start_date: string;
  status: WeeklyReviewStatus;
  checklist_state: WeeklyReviewChecklistState;
  went_well: string | null;
  stop_doing: string | null;
  start_doing: string | null;
  weekly_goals: WeeklyGoalItem[];
  ai_summary: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface WeeklyReviewUpdateIn {
  checklist_state?: Partial<WeeklyReviewChecklistState>;
  went_well?: string | null;
  stop_doing?: string | null;
  start_doing?: string | null;
  weekly_goals?: WeeklyGoalItem[];
}

export interface WeeklyReviewHabitItemOut {
  habit_id: string;
  title: string;
  icon: string;
  color: string;
  cadence_type: string;
  direction: string;
  unit: string | null;
  completed_periods: number;
  scheduled_periods: number;
  week_value: number;
  week_target: number;
  adherence_pct: number;
  status: string;
  current_streak: number;
  streak_unit: "days" | "weeks";
}

export interface WeeklyReviewHabitSummaryOut {
  week_start_date: string;
  week_end_date: string;
  active_habits_count: number;
  overall_adherence_pct: number;
  items: WeeklyReviewHabitItemOut[];
}

export interface ActiveQuarterSmartActionOut {
  goal_id: string;
  goal_title: string;
  is_domino: boolean;
  action: SmartActionItem;
  is_stale: boolean;
}

export interface ActiveQuarterFocusOut {
  year: number;
  quarter_number: number;
  quarter_id: string;
  theme: string | null;
  notes: string | null;
  review_date: string | null;
  domino_goal: GoalOut | null;
  primary_goal: GoalOut | null;
  micro_goals: MicroGoalItem[];
  smart_actions: ActiveQuarterSmartActionOut[];
  stale_actions_count: number;
  total_smart_hours: number;
  weekly_hours_needed: number;
  weekly_hours_budget: number | null;
  anti_failure_rule: AntiFailureRule | null;
}

export interface WeeklyReviewSnapshotOut {
  review_id: string;
  week_start_date: string;
  overdue_tasks: TaskOut[];
  inbox_tasks: TaskOut[];
  today_tasks: TaskOut[];
  week_tasks: TaskOut[];
  unscheduled_home_tasks: TaskOut[];
  unscheduled_project_tasks: TaskOut[];
  waiting_for_tasks: TaskOut[];
  someday_maybe_tasks: TaskOut[];
  annual_goals: GoalOut[];
  completed_this_week_count: number;
  previous_week_goals: WeeklyGoalItem[];
  previous_week_review_id?: string | null;
  previous_week_start_date?: string | null;
  is_past_week?: boolean;
  habit_summary?: WeeklyReviewHabitSummaryOut | null;
  active_quarter_focus?: ActiveQuarterFocusOut | null;
}

// Milestone 1.3: Google Calendar (Read-Only) & AI Assistant

export interface AvailableCalendarItem {
  id: string;
  summary: string;
  primary: boolean;
  background_color: string | null;
}

export interface CalendarStatusOut {
  configured: boolean;
  connected: boolean;
  email: string | null;
  selected_calendar_ids: string[];
  available_calendars: AvailableCalendarItem[];
  last_synced_at: string | null;
}

export interface CalendarOAuthStartOut {
  auth_url: string;
}

export interface CalendarSyncOut {
  synced_events: number;
  last_synced_at: string;
}

export interface CalendarEventOut {
  id: string;
  external_event_id: string;
  calendar_id: string;
  title: string;
  start_at: string;
  end_at: string;
  is_all_day: boolean;
  location: string | null;
  status: string;
}

export interface FreeSlotOut {
  date: string;
  start_at: string;
  end_at: string;
  duration_minutes: number;
}

export interface CalendarEventsOut {
  connected: boolean;
  last_synced_at: string | null;
  events: CalendarEventOut[];
  free_slots: FreeSlotOut[];
}

export type AIProviderType =
  | "ollama"
  | "openrouter"
  | "gemini"
  | "anthropic"
  | "openai"
  | "custom";

export interface AISettingsOut {
  provider: AIProviderType;
  model: string;
  base_url: string | null;
  has_api_key: boolean;
  api_key_masked: string | null;
  temperature: number;
  timezone: string;
  work_start_hour: number;
  work_end_hour: number;
}

export interface AISettingsUpdateIn {
  provider: AIProviderType;
  model: string;
  base_url?: string | null;
  api_key?: string | null;
  clear_api_key?: boolean;
  temperature?: number;
  timezone?: string;
  work_start_hour?: number;
  work_end_hour?: number;
}

export interface AITestIn {
  provider?: AIProviderType;
  model?: string;
  base_url?: string | null;
  api_key?: string | null;
}

export interface AITestOut {
  ok: boolean;
  provider: string;
  model: string;
  message: string;
  latency_ms: number;
}

export type EnergyLevel = "low" | "medium" | "high";

export interface FocusAdvisorRequestIn {
  available_minutes?: number | null;
  energy_level?: EnergyLevel | null;
  focus_note?: string | null;
}

export interface FocusRecommendationOut {
  task_id: string | null;
  title: string;
  reason: string;
  suggested_minutes: number | null;
}

export interface FocusAdvisorOut {
  summary: string;
  recommendations: FocusRecommendationOut[];
  provider: string;
  model: string;
  generated_at: string;
}

export interface ChronicPostponedTaskOut {
  id: string;
  title: string;
  postpone_count: number;
}

export interface WeeklyReviewCopilotOut {
  review_id: string;
  summary: string;
  went_well_draft: string;
  stop_doing_draft: string;
  start_doing_draft: string;
  suggested_weekly_goals: string[];
  chronic_postponed_tasks: ChronicPostponedTaskOut[];
  provider: string;
  model: string;
}

export interface AIMessageOut {
  id: string;
  session_id: string;
  context_type: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

export interface AIChatOut {
  user_message: AIMessageOut;
  assistant_message: AIMessageOut;
  provider: string;
  model: string;
}

export type CoachingMode =
  | "step1_obstacles"
  | "step2_retrospective"
  | "step3_direction"
  | "step4_goals"
  | "step5_smart_actions"
  | "step6_one_pager"
  | "quarterly_review";

export interface CoachingContext {
  mode: CoachingMode;
  year: number;
  quarterNumber?: number;
  title: string;
}

export interface GoalCoachDraftRequestIn {
  coaching_mode: CoachingMode;
  session_id: string;
  year?: number | null;
  quarter_number?: number | null;
}

export interface GoalCoachDraftResponse {
  coaching_mode: CoachingMode;
  summary: string;
  annual_plan_patch?: Partial<AnnualPlanUpdateIn> | null;
  quarter_patch?: {
    quarter_number?: number;
    theme?: string | null;
    notes?: string | null;
    micro_goals?: MicroGoalItem[];
    weekly_hours_budget?: number | null;
    quarterly_review?: QuarterlyReviewData | null;
  } | null;
  suggested_goals?: Array<{
    title: string;
    area_name?: string | null;
    quarter_number?: number | null;
    expected_outcome?: string | null;
    is_domino?: boolean;
    target_value?: number | null;
    unit?: string | null;
    status?: GoalStatus;
  }>;
  suggested_smart_actions?: Array<{
    goal_id?: string | null;
    goal_title?: string | null;
    text: string;
    due_date?: string | null;
    estimated_hours?: number | null;
    is_specific_measurable?: boolean;
    is_realistic?: boolean;
  }>;
}

// GTA Mission Map: Places, Geocoding, Visit Engine & Follow-ups

export interface PlaceSummaryOut {
  id: string;
  name: string;
  slug: string;
  address: string | null;
  latitude: number;
  longitude: number;
  radius_meters: number;
  monogram: string;
  color: string | null;
  area_id: string | null;
  area_name: string | null;
}

export interface PlaceOut extends PlaceSummaryOut {
  external_place_id: string | null;
  is_archived: boolean;
  open_task_count: number;
  created_at: string;
  updated_at: string;
}

export interface PlaceCreateIn {
  name: string;
  slug?: string | null;
  address?: string | null;
  latitude: number;
  longitude: number;
  radius_meters?: number;
  monogram?: string | null;
  color?: string | null;
  area_id?: string | null;
  external_place_id?: string | null;
}

export interface PlaceUpdateIn {
  name?: string;
  slug?: string | null;
  address?: string | null;
  latitude?: number;
  longitude?: number;
  radius_meters?: number;
  monogram?: string | null;
  color?: string | null;
  area_id?: string | null;
  external_place_id?: string | null;
  is_archived?: boolean;
}

export interface ResolvedLocationOut {
  label: string;
  address: string | null;
  latitude: number;
  longitude: number;
  radius_meters: number;
  monogram: string;
  color: string | null;
  place_id: string | null;
  is_saved_place: boolean;
}

export interface PlaceSearchResultOut {
  provider: string;
  external_place_id: string | null;
  name: string;
  address: string | null;
  latitude: number;
  longitude: number;
}

export interface LocationSearchOut {
  provider: string;
  results: PlaceSearchResultOut[];
}

export interface LastPositionOut {
  latitude: number;
  longitude: number;
  accuracy_meters: number | null;
  recorded_at: string;
  source: string;
}

export interface LocationSettingsOut {
  enabled: boolean;
  webhook_configured: boolean;
  webhook_url: string;
  webhook_token_masked: string;
  min_dwell_seconds: number;
  default_radius_meters: number;
  revisit_cooldown_minutes: number;
  places_provider: string;
  last_position: LastPositionOut | null;
}

export interface LocationSettingsUpdateIn {
  enabled?: boolean;
  min_dwell_seconds?: number;
  default_radius_meters?: number;
  revisit_cooldown_minutes?: number;
}

export interface WebhookTokenRotateOut {
  webhook_token: string;
  webhook_url: string;
  settings: LocationSettingsOut;
}

export interface LocationVisitOut {
  id: string;
  task_id: string;
  place_id: string | null;
  location_label: string;
  latitude: number;
  longitude: number;
  source: string;
  arrived_at: string;
  departed_at: string | null;
  dwell_seconds: number;
  min_distance_meters: number | null;
  status: string;
  resolved_at: string | null;
  followup_task_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface PendingVisitItemOut {
  visit_id: string;
  task_id: string;
  task_title: string;
  task_status: TaskStatus;
  task_priority: Priority;
  task_due_date: string | null;
  area_id: string | null;
  area_name: string | null;
  project_id: string | null;
  project_name: string | null;
  goal_id: string | null;
  goal_title: string | null;
  arrived_at: string;
  departed_at: string | null;
  dwell_seconds: number;
  min_distance_meters: number | null;
  source: string;
}

export interface PendingVisitGroupOut {
  group_key: string;
  place_id: string | null;
  location_label: string;
  monogram: string;
  color: string | null;
  latitude: number;
  longitude: number;
  source: string;
  arrived_at: string;
  departed_at: string | null;
  dwell_seconds: number;
  visits: PendingVisitItemOut[];
}

export interface PendingVisitsOut {
  groups: PendingVisitGroupOut[];
  total_pending_tasks: number;
}

export interface FollowUpTaskIn {
  title: string;
  due_date?: string | null;
  due_time?: string | null;
  status?: "active" | "waiting_for";
  priority?: Priority;
  keep_location?: boolean;
}

export interface VisitResolveIn {
  action: "complete" | "not_yet" | "dismiss";
  followup?: FollowUpTaskIn | null;
}

export interface VisitResolveOut {
  visit: LocationVisitOut;
  completed_task: TaskOut | null;
  followup_task: TaskOut | null;
}

export interface TimelineImportOut {
  segments_scanned: number;
  visits_matched: number;
  pending_created: number;
}

export interface CheckinIn {
  latitude: number;
  longitude: number;
  accuracy_meters?: number | null;
}

export interface CheckinOut {
  last_position: LastPositionOut;
  matched_count: number;
  pending_visits: LocationVisitOut[];
}

// Tempo libero (Leisure Library & Evening AI Advisor)

export type LeisureCategory =
  | "book"
  | "movie"
  | "series"
  | "video"
  | "course"
  | "podcast"
  | "game";

export type LeisureStatus =
  | "suggested"
  | "to_consume"
  | "in_progress"
  | "paused"
  | "completed"
  | "dropped"
  | "rejected";

export type LeisureSource = "manual" | "mcp" | "apple_podcasts" | "spotify";

export type LeisureView = "active" | "suggested" | "history" | "all";
export type LeisureAdvisorMode = "mix" | "backlog_only" | "discover_only";
export type LeisureRecommendationSource =
  | "in_progress"
  | "paused"
  | "backlog"
  | "discovery";

export interface LeisureItemOut {
  id: string;
  title: string;
  category: LeisureCategory;
  status: LeisureStatus;
  creator: string | null;
  url: string | null;
  energy_level: EnergyLevel | null;
  estimated_minutes: number | null;
  progress_note: string | null;
  rating: number | null;
  notes: string | null;
  tags: string[];
  area_id: string | null;
  area_name: string | null;
  goal_id: string | null;
  goal_title: string | null;
  linked_task_id: string | null;
  linked_task_title: string | null;
  source?: LeisureSource;
  external_id?: string | null;
  show_title?: string | null;
  external_metadata?: Record<string, unknown> | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface LeisureItemCreateIn {
  title: string;
  category: LeisureCategory;
  status?: LeisureStatus;
  creator?: string | null;
  show_title?: string | null;
  url?: string | null;
  energy_level?: EnergyLevel | null;
  estimated_minutes?: number | null;
  progress_note?: string | null;
  rating?: number | null;
  notes?: string | null;
  tags?: string[];
  area_id?: string | null;
  goal_id?: string | null;
}

export interface LeisureItemUpdateIn {
  title?: string;
  category?: LeisureCategory;
  status?: LeisureStatus;
  creator?: string | null;
  show_title?: string | null;
  url?: string | null;
  energy_level?: EnergyLevel | null;
  estimated_minutes?: number | null;
  progress_note?: string | null;
  rating?: number | null;
  notes?: string | null;
  tags?: string[];
  area_id?: string | null;
  goal_id?: string | null;
}

export interface LeisureQueryParams {
  view?: LeisureView;
  status?: LeisureStatus;
  category?: LeisureCategory;
  energy_level?: EnergyLevel;
  max_minutes?: number;
  area_id?: string;
  tag?: string;
  q?: string;
  show_title?: string;
  source?: LeisureSource;
}

export interface PodcastShowSummaryOut {
  show_title: string;
  creator: string | null;
  in_progress_count: number;
  completed_count: number;
  to_consume_count: number;
  total_count: number;
  last_activity_at: string | null;
  sources: string[];
}

export interface PodcastSyncCountsOut {
  created: number;
  updated: number;
  skipped: number;
  filtered_out: number;
}

export interface ApplePodcastsStatusOut {
  enabled: boolean;
  webhook_configured: boolean;
  webhook_url: string;
  webhook_token_masked: string;
  last_synced_at: string | null;
  last_counts: PodcastSyncCountsOut | null;
  client_hostname: string | null;
}

export interface SpotifyStatusOut {
  configured: boolean;
  connected: boolean;
  display_name: string | null;
  email: string | null;
  scopes: string[];
  music_ready: boolean;
  last_synced_at: string | null;
  last_sync_status: string | null;
  last_sync_error: string | null;
}

export interface PodcastSyncFiltersOut {
  lookback_days: number;
  min_played_seconds: number;
  min_played_pct: number;
}

export interface PodcastIntegrationsStatusOut {
  apple_podcasts: ApplePodcastsStatusOut;
  spotify: SpotifyStatusOut;
  filters: PodcastSyncFiltersOut;
}

export interface PodcastSyncSettingsUpdateIn {
  apple_podcasts_enabled?: boolean;
  lookback_days?: number;
  min_played_seconds?: number;
  min_played_pct?: number;
}

export interface ApplePodcastsTokenRotateOut {
  token: string;
  token_masked: string;
  webhook_url: string;
}

export interface SpotifyOAuthStartOut {
  auth_url: string;
}

export interface SpotifySyncOut {
  synced: boolean;
  skipped_fresh: boolean;
  connected: boolean;
  created: number;
  updated: number;
  skipped: number;
  filtered_out: number;
  shows_scanned: number;
  last_synced_at: string | null;
  error: string | null;
}

export interface LeisureCountsOut {
  suggested?: number;
  to_consume: number;
  in_progress: number;
  paused: number;
  completed: number;
  dropped: number;
  active_total: number;
  history_total: number;
  by_category: Record<LeisureCategory, number>;
  completed_by_category: Record<LeisureCategory, number>;
}

export interface LeisurePromoteTaskIn {
  status?: "inbox" | "active";
  title?: string | null;
}

export interface LeisurePromoteTaskOut {
  item: LeisureItemOut;
  task: TaskOut;
}

export interface LeisureProfileOut {
  bio_preferences: string;
  favorite_tags: string[];
  avoid_tags: string[];
}

export interface LeisureProfileUpdateIn {
  bio_preferences: string;
  favorite_tags: string[];
  avoid_tags: string[];
}

export interface LeisureAdvisorRequestIn {
  available_minutes?: number | null;
  energy_level?: EnergyLevel | null;
  mode?: LeisureAdvisorMode;
  categories?: LeisureCategory[] | null;
  mood_note?: string | null;
}

export interface LeisureRecommendationOut {
  source: LeisureRecommendationSource;
  leisure_item_id: string | null;
  title: string;
  category: LeisureCategory;
  creator: string | null;
  reason: string;
  suggested_minutes: number | null;
  energy_level: EnergyLevel | null;
  tags: string[];
}

export interface LeisureAdvisorOut {
  summary: string;
  recommendations: LeisureRecommendationOut[];
  provider: string;
  model: string;
  generated_at: string;
}

// Remote MCP Server (OAuth 2.1 + Personal Access Tokens)

export type McpScopeType = "read" | "read write";

export interface McpTokenOut {
  id: string;
  name: string;
  token_prefix: string;
  token_type: string;
  scope: string;
  client_id: string | null;
  last_used_at: string | null;
  expires_at: string | null;
  created_at: string;
}

export interface McpTokenCreateIn {
  name: string;
  scope: McpScopeType;
}

export interface McpTokenCreateOut {
  token: string;
  item: McpTokenOut;
}

export interface McpOAuthClientOut {
  client_id: string;
  client_name: string;
  redirect_uris: string[];
  active_tokens_count: number;
  last_used_at: string | null;
  created_at: string;
}

export interface McpSettingsOut {
  mcp_url: string;
  enabled: boolean;
  read_only: boolean;
  personal_tokens: McpTokenOut[];
  oauth_clients: McpOAuthClientOut[];
}

export interface McpSettingsUpdateIn {
  enabled?: boolean;
  read_only?: boolean;
}

export interface OAuthConsentInfoOut {
  client_id: string;
  client_name: string;
  redirect_host: string;
  scope: string;
  read_only_mode: boolean;
  mcp_enabled: boolean;
}

export interface OAuthConsentDecisionOut {
  redirect_url: string;
}

// Habit Tracker

export type HabitCadence = "daily" | "weekdays" | "weekly";
export type HabitMetricType = "boolean" | "count" | "quantity";
export type HabitDirection = "at_least" | "at_most";
export type HabitStatus = "active" | "paused" | "archived";
export type HabitLogType = "entry" | "freeze";
export type HabitLogSource =
  | "manual"
  | "task"
  | "apple_health"
  | "api"
  | "mcp";
export type HabitPeriodStatus =
  | "completed"
  | "partial"
  | "pending"
  | "missed"
  | "exceeded"
  | "frozen"
  | "paused"
  | "rest"
  | "in_progress"
  | "on_track"
  | "future";

export interface PausedInterval {
  start: string;
  end: string | null;
}

export interface HabitDayCellOut {
  date: string;
  status: HabitPeriodStatus;
  value: number;
  target: number;
  has_task_log: boolean;
  has_freeze: boolean;
}

export interface HabitLogOut {
  id: string;
  habit_id: string;
  log_date: string;
  log_type: HabitLogType;
  value: number;
  source: HabitLogSource;
  task_id: string | null;
  task_title: string | null;
  external_id: string | null;
  note: string | null;
  created_at: string;
  updated_at: string;
}

export interface HabitOut {
  id: string;
  title: string;
  description: string | null;
  icon: string;
  color: string;
  cadence_type: HabitCadence;
  target_weekdays: number[] | null;
  metric_type: HabitMetricType;
  direction: HabitDirection;
  target_value: number;
  unit: string | null;
  status: HabitStatus;
  paused_intervals: PausedInterval[];
  freeze_allowance_per_month: number;
  start_date: string;
  area_id: string | null;
  goal_id: string | null;
  linked_project_id: string | null;
  health_metric_key: string | null;
  sort_order: number;
  created_at: string;
  updated_at: string;
  area_name: string | null;
  goal_title: string | null;
  linked_project_name: string | null;
  today_status: HabitPeriodStatus;
  today_value: number;
  current_period_status: HabitPeriodStatus;
  current_period_value: number;
  current_period_target: number;
  current_period_progress: number;
  current_streak: number;
  best_streak: number;
  streak_unit: "days" | "weeks";
  adherence_30d: number;
  freezes_used_this_month: number;
  can_freeze_previous_period: boolean;
  previous_missed_date: string | null;
  recent_history: HabitDayCellOut[];
  linked_tasks_count: number;
  today_has_task_log: boolean;
}

export interface HabitDetailOut extends HabitOut {
  linked_tasks: TaskOut[];
  recent_logs: HabitLogOut[];
}

export interface HabitHistoryOut {
  habit_id: string;
  start_date: string;
  end_date: string;
  cadence_type: HabitCadence;
  direction: HabitDirection;
  target_value: number;
  unit: string | null;
  cells: HabitDayCellOut[];
  logs: HabitLogOut[];
}

export interface HabitTodaySummaryOut {
  date: string;
  due_today_count: number;
  completed_today_count: number;
  at_risk_streak_count: number;
  habits: HabitOut[];
}

export interface HabitLogMutationOut {
  habit: HabitOut;
  log: HabitLogOut | null;
}

export interface HabitCreate {
  title: string;
  description?: string | null;
  icon?: string;
  color?: string;
  cadence_type?: HabitCadence;
  target_weekdays?: number[] | null;
  metric_type?: HabitMetricType;
  direction?: HabitDirection;
  target_value?: number;
  unit?: string | null;
  freeze_allowance_per_month?: number;
  start_date?: string | null;
  area_id?: string | null;
  goal_id?: string | null;
  linked_project_id?: string | null;
  health_metric_key?: string | null;
  sort_order?: number;
}

export interface HabitUpdate {
  title?: string;
  description?: string | null;
  icon?: string;
  color?: string;
  cadence_type?: HabitCadence;
  target_weekdays?: number[] | null;
  metric_type?: HabitMetricType;
  direction?: HabitDirection;
  target_value?: number;
  unit?: string | null;
  status?: HabitStatus;
  freeze_allowance_per_month?: number;
  start_date?: string | null;
  area_id?: string | null;
  goal_id?: string | null;
  linked_project_id?: string | null;
  health_metric_key?: string | null;
  sort_order?: number;
}

export interface HabitLogCreate {
  log_date?: string | null;
  value?: number;
  mode?: "set" | "increment";
  source?: HabitLogSource;
  external_id?: string | null;
  note?: string | null;
}

export interface HabitFreezeCreate {
  log_date?: string | null;
  note?: string | null;
}

export interface HabitCreateTaskRequest {
  title?: string | null;
  due_date?: string | null;
  due_time?: string | null;
  priority?: Priority;
  estimated_minutes?: number | null;
}

export interface HabitQueryParams {
  status?: HabitStatus;
  area_id?: string;
  goal_id?: string;
  cadence_type?: HabitCadence;
  include_archived?: boolean;
  reference_date?: string;
}

// Apple Health Integration (iOS)

export interface HealthSleepNightOut {
  id: string;
  sleep_date: string; // YYYY-MM-DD
  total_sleep_minutes: number;
  total_sleep_hours: number;
  in_bed_minutes: number | null;
  awake_minutes: number | null;
  rem_minutes: number | null;
  core_minutes: number | null;
  deep_minutes: number | null;
  bedtime_at: string | null;
  wake_at: string | null;
  source_name: string | null;
  external_id: string;
  meets_target: boolean | null;
  synced_at: string;
}

export interface HealthWorkoutOut {
  id: string;
  external_id: string;
  workout_date: string; // YYYY-MM-DD
  activity_type: string;
  activity_name: string;
  started_at: string;
  ended_at: string;
  duration_minutes: number;
  active_energy_kcal: number | null;
  distance_meters: number | null;
  avg_heart_rate: number | null;
  is_indoor: boolean | null;
  source_name: string | null;
  counts_for_habits: boolean;
  matched_task_id: string | null;
  matched_task_title: string | null;
  synced_at: string;
}

export interface HealthSummaryOut {
  enabled: boolean;
  last_synced_at: string | null;
  last_device_name: string | null;
  days: number;
  sleep_target_hours: number | null;
  sleep_habit_id: string | null;
  sleep_avg_hours: number | null;
  sleep_nights_passed: number;
  sleep_nights_total: number;
  latest_sleep: HealthSleepNightOut | null;
  recent_sleep: HealthSleepNightOut[];
  workouts_total_count: number;
  workouts_counted_count: number;
  workouts_total_minutes: number;
  recent_workouts: HealthWorkoutOut[];
}

export interface HealthSettingsOut {
  enabled: boolean;
  min_workout_minutes: number;
  excluded_workout_types: string[];
  auto_complete_linked_tasks: boolean;
  backfill_days: number;
  last_synced_at: string | null;
  last_device_name: string | null;
  last_sleep_count: number;
  last_workout_count: number;
}

export interface HealthSettingsUpdate {
  enabled?: boolean;
  min_workout_minutes?: number;
  excluded_workout_types?: string[];
  auto_complete_linked_tasks?: boolean;
  backfill_days?: number;
}

// Wiki & Obsidian Notes

export interface WikiTreeNodeOut {
  name: string;
  path: string;
  type: "folder" | "file";
  title?: string | null;
  is_daily?: boolean;
  daily_date?: string | null;
  updated_at?: string | null;
  children: WikiTreeNodeOut[];
}

export interface WikiNoteSummaryOut {
  path: string;
  title: string;
  is_daily: boolean;
  daily_date: string | null;
  tags: string[];
  updated_at: string;
}

export interface WikiTreeOut {
  today_daily_path: string;
  tree: WikiTreeNodeOut[];
  notes: WikiNoteSummaryOut[];
}

export interface WikiBacklinkOut {
  path: string;
  title: string;
}

export type WikiEntityType = "project" | "goal" | "task";

export interface WikiEntityLinkOut {
  id: string;
  note_path: string;
  entity_type: WikiEntityType;
  entity_id: string;
  entity_title: string | null;
  created_at: string;
}

export interface WikiNoteOut {
  path: string;
  title: string;
  content: string;
  etag: string;
  is_daily: boolean;
  daily_date: string | null;
  is_today_daily: boolean;
  wikilinks: string[];
  tags: string[];
  backlinks: WikiBacklinkOut[];
  entity_links: WikiEntityLinkOut[];
  toggled_task_ids?: string[];
  created_at: string;
  updated_at: string;
}

export interface WikiFolderOut {
  path: string;
  name: string;
}

export interface WikiLinkedNoteOut {
  link_id: string;
  note_path: string;
  note_title: string;
  is_daily: boolean;
  daily_date: string | null;
  updated_at: string;
}
