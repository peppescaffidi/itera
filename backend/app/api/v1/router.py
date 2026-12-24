from fastapi import APIRouter, Depends

from app.api.v1.ai import router as ai_router
from app.api.v1.annual_plans import router as annual_plans_router
from app.api.v1.areas import router as areas_router
from app.api.v1.auth import router as auth_router
from app.api.v1.calendar import public_router as calendar_public_router
from app.api.v1.calendar import router as calendar_router
from app.api.v1.goals import router as goals_router
from app.api.v1.habits import router as habits_router
from app.api.v1.health import router as health_router
from app.api.v1.leisure import router as leisure_router
from app.api.v1.locations import public_router as locations_public_router
from app.api.v1.locations import router as locations_router
from app.api.v1.mcp_settings import router as mcp_settings_router
from app.api.v1.places import router as places_router
from app.api.v1.podcast_integrations import public_router as podcast_integrations_public_router
from app.api.v1.podcast_integrations import router as podcast_integrations_router
from app.api.v1.projects import router as projects_router
from app.api.v1.settings import router as settings_router
from app.api.v1.spotify import public_router as spotify_public_router
from app.api.v1.spotify import router as spotify_router
from app.api.v1.tasks import router as tasks_router
from app.api.v1.weekly_reviews import router as weekly_reviews_router
from app.api.v1.wiki import router as wiki_router
from app.core.auth import require_allowed_user
from app.core.extensions import get_registered_routers, load_extensions

load_extensions()

api_v1_public_router = APIRouter(prefix="/api/v1")
api_v1_public_router.include_router(calendar_public_router)
api_v1_public_router.include_router(locations_public_router)
api_v1_public_router.include_router(podcast_integrations_public_router)
api_v1_public_router.include_router(spotify_public_router)

api_v1_router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_allowed_user)])
api_v1_router.include_router(auth_router)
api_v1_router.include_router(areas_router)
api_v1_router.include_router(projects_router)
api_v1_router.include_router(tasks_router)
api_v1_router.include_router(annual_plans_router)
api_v1_router.include_router(goals_router)
api_v1_router.include_router(habits_router)
api_v1_router.include_router(health_router)
api_v1_router.include_router(weekly_reviews_router)
api_v1_router.include_router(calendar_router)
api_v1_router.include_router(places_router)
api_v1_router.include_router(locations_router)
api_v1_router.include_router(settings_router)
api_v1_router.include_router(ai_router)
api_v1_router.include_router(leisure_router)
api_v1_router.include_router(podcast_integrations_router)
api_v1_router.include_router(spotify_router)
api_v1_router.include_router(mcp_settings_router)
api_v1_router.include_router(wiki_router)

for _ext_router in get_registered_routers(public=True):
    api_v1_public_router.include_router(_ext_router)

for _ext_router in get_registered_routers(public=False):
    api_v1_router.include_router(_ext_router)
