from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes import health
from app.routes import analyze
from app.routes import chat
from app.routes import repositories
from app.routes import investigate
from app.routes import auth
from app.auth.config import load_config
from app.auth.redaction import install_log_redaction

install_log_redaction()
# Fails startup if AUTH_DISABLED is set outside APP_ENV=development.
auth_config = load_config()


app = FastAPI(
    title="CodeScout API",
    description="AI-powered code repository analysis and exploration platform",
    version="1.0.0",
)

# Enable CORS for frontend requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(auth_config.allowed_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(analyze.router)
app.include_router(chat.router)
app.include_router(repositories.router)
app.include_router(investigate.router)