from fastapi import APIRouter, Request

from app.schemas.health import HealthResponse

router = APIRouter(tags=["Estado"])


@router.get("/health", response_model=HealthResponse, operation_id="get_health")
def get_health(request: Request) -> HealthResponse:
    """Check the process without contacting OpenAI or exposing its credentials."""
    return HealthResponse(openai_configured=request.app.state.settings.openai_configured)
