from fastapi import FastAPI

from app.api.routes.auth import router as auth_router
from app.api.routes.trips import router as trips_router
from app.api.routes.locations import router as locations_router


app = FastAPI(
    title="AI Travel Planner API",
    description="Backend API for AUREVO",
    version="1.0.0"
)

app.include_router(auth_router)
app.include_router(trips_router)
app.include_router(locations_router)


@app.get("/")
def home():
    return {
        "message": "Welcome to AUREVO API"
    }


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": "aurevo"
    }