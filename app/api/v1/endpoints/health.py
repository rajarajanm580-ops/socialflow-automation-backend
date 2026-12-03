from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "SocialFlow Automation",
        "message": "API is running successfully"
    }