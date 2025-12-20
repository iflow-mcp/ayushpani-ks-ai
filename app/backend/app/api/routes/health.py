from fastapi import APIRouter

router = APIRouter(tags=["health"])

# TUI uses this endpoint for connection check
@router.get("/ping")
async def ping():
    return {"status": "ok"}

@router.get("/api/health")
async def health_check():
    return {"status": "ok", "message": "Backend is running"}