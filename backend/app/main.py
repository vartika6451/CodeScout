from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes import health
from app.routes import analyze
from app.routes import chat
from app.routes import repositories
from app.routes import investigate
from app.security import get_allowed_origins
from app.routes import security


app = FastAPI(
    title="CodeScout API",
    description="AI-powered code repository analysis and exploration platform",
    version="1.0.0",
)

# Enable CORS for the frontend. Origins come from CORS_ALLOWED_ORIGINS (see .env.example).
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(health.router)
app.include_router(analyze.router)
app.include_router(chat.router)
app.include_router(repositories.router)
app.include_router(investigate.router)
app.include_router(security.router)
