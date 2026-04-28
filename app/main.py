"""AgenticBank — FastAPI application entry point."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.requests import Request
from fastapi.responses import HTMLResponse

from app.database import init_db
from app.api import workflows, traces, governance, stream


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await _preload_policies()
    yield


async def _preload_policies():
    """Pre-load and version all policies into the DB on startup."""
    from app.core import policy_engine
    from app.database import AsyncSessionLocal
    policy_keys = ["lending_policy", "kyc_policy", "aml_policy", "sanctions_policy"]
    async with AsyncSessionLocal() as session:
        for key in policy_keys:
            try:
                await policy_engine.ensure_policy_versioned(key, session)
            except Exception as e:
                print(f"[WARN] Could not load policy {key}: {e}")
        await session.commit()
    print(f"[OK] Policies loaded: {', '.join(policy_keys)}")


app = FastAPI(
    title="AgenticBank",
    description="Agentic Enterprise Banking Architecture — POC",
    version="1.0.0",
    lifespan=lifespan,
)

# Mount static files
import os
os.makedirs("app/web/static", exist_ok=True)
app.mount("/static", StaticFiles(directory="app/web/static"), name="static")
templates = Jinja2Templates(directory="app/web/templates")

# API routers
app.include_router(workflows.router, prefix="/api", tags=["Workflows"])
app.include_router(traces.router, prefix="/api", tags=["Traces"])
app.include_router(governance.router, prefix="/api", tags=["Governance"])
app.include_router(stream.router, prefix="/api", tags=["Stream"])


# ─── Health endpoint ──────────────────────────────────────────────────────────

@app.get("/api/health")
async def health():
    from app.config import settings
    api_key_set = (
        settings.anthropic_api_key
        and settings.anthropic_api_key != "not-set"
        and not settings.anthropic_api_key.startswith("your-")
    )
    return {
        "status": "ok",
        "api_key_configured": api_key_set,
        "api_key_hint": settings.anthropic_api_key[:12] + "..." if api_key_set else "NOT SET — edit .env",
        "database": settings.database_url.split("@")[-1],  # host/db only, no credentials
    }


# ─── UI Routes ────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request})


@app.get("/workflows/{run_id}", response_class=HTMLResponse)
async def workflow_detail(request: Request, run_id: str):
    return templates.TemplateResponse("workflow_detail.html", {"request": request, "run_id": run_id})


@app.get("/traces/{trace_id}", response_class=HTMLResponse)
async def trace_viewer(request: Request, trace_id: str):
    return templates.TemplateResponse("trace_viewer.html", {"request": request, "trace_id": trace_id})


@app.get("/governance", response_class=HTMLResponse)
async def governance_dashboard(request: Request):
    return templates.TemplateResponse("governance.html", {"request": request})


@app.get("/policies", response_class=HTMLResponse)
async def policy_viewer(request: Request):
    return templates.TemplateResponse("policy_viewer.html", {"request": request})
