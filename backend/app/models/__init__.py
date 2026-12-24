from app.core.extensions import load_extensions
from app.models.annual_plan import AnnualPlan, Quarter
from app.models.area import Area
from app.models.calendar import CalendarConnection, CalendarEventCache
from app.models.goal import Goal
from app.models.habit import (
    Habit,
    HabitCadence,
    HabitDirection,
    HabitLog,
    HabitLogSource,
    HabitLogType,
    HabitMetricType,
    HabitStatus,
)
from app.models.health import HealthSleepNight, HealthWorkout
from app.models.leisure import (
    LeisureCategory,
    LeisureEnergy,
    LeisureItem,
    LeisureSource,
    LeisureStatus,
)
from app.models.location import LocationVisit
from app.models.mcp_auth import McpOAuthClient, McpOAuthCode, McpToken
from app.models.media_connection import MediaConnection
from app.models.place import Place
from app.models.project import Project
from app.models.settings_ai import AIMessage, AppSetting
from app.models.task import Task, TaskStatus
from app.models.user import User, UserWebhookToken
from app.models.weekly_review import WeeklyReview
from app.models.wiki import ActivityLog, WikiEntityLink, WikiNote

__all__ = [
    "ActivityLog",
    "AIMessage",
    "AnnualPlan",
    "AppSetting",
    "Area",
    "CalendarConnection",
    "CalendarEventCache",
    "Goal",
    "Habit",
    "HabitCadence",
    "HabitDirection",
    "HabitLog",
    "HabitLogSource",
    "HabitLogType",
    "HabitMetricType",
    "HabitStatus",
    "HealthSleepNight",
    "HealthWorkout",
    "LeisureCategory",
    "LeisureEnergy",
    "LeisureItem",
    "LeisureSource",
    "LeisureStatus",
    "LocationVisit",
    "McpOAuthClient",
    "McpOAuthCode",
    "McpToken",
    "MediaConnection",
    "Place",
    "Project",
    "Quarter",
    "Task",
    "TaskStatus",
    "User",
    "UserWebhookToken",
    "WeeklyReview",
    "WikiEntityLink",
    "WikiNote",
]

load_extensions()
