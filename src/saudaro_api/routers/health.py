from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter(prefix="/v1", tags=["health"])


class HealthOut(BaseModel):
    status: str
    request_id: str


@router.api_route("/health", methods=["GET", "HEAD"], response_model=HealthOut)
async def health(request: Request) -> HealthOut:
    return HealthOut(status="ok", request_id=request.state.request_id)
