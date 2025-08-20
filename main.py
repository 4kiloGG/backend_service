from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from core.config import get_settings

from routers.registration.router import router as registration_router
from routers.auth.router import router as auth_router
from routers.auth.confirmation_router import router as confirmation_router
from routers.profile.router import router as profile_router

settings = get_settings()
app = FastAPI(title="Gibi Gubae API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["System"])  # lightweight liveness check
def health():
    return {"status": "ok"}

app.include_router(registration_router)
app.include_router(auth_router)
app.include_router(confirmation_router)
app.include_router(profile_router)
