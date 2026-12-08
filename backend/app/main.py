import os
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from backend.app.core.config import settings
from backend.app.controllers import (
    approval_controller,
    auth_controller,
    budget_controller,
    classification_controller,
    expense_controller,
    kpi_controller,
    project_controller,
    receipt_controller,
    report_controller,
    user_controller,
)

app = FastAPI(
    title="Liquidio - Expense Classification & Liquidation Reporting System",
    description="Backend API for DOST-funded project office at CIT-U",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# REQ-407: redirect plain HTTP to HTTPS when deployed behind TLS. Behind a proxy (Render)
# uvicorn must run with --proxy-headers so X-Forwarded-Proto sets the scheme. The health
# check is exempt because the platform calls it internally over plain HTTP.
if settings.FORCE_HTTPS:
    @app.middleware("http")
    async def https_redirect(request: Request, call_next):
        if request.url.scheme == "http" and request.url.path != "/api/health":
            return RedirectResponse(str(request.url.replace(scheme="https")), status_code=308)
        return await call_next(request)

# CORS matters only when the frontend runs on another origin (Vite dev server, or the
# SPA hosted on Vercel); the SPA built into this server is same-origin. Tokens travel in
# the Authorization header, so no cookies / credentials are allowed cross-origin.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.CORS_ORIGIN_REGEX or None,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition", "Retry-After"],
    max_age=600,
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if request.url.scheme == "https" or settings.FORCE_HTTPS:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response


# Register API route controllers
app.include_router(auth_controller.router)
app.include_router(user_controller.router)
app.include_router(project_controller.router)
app.include_router(budget_controller.router)
app.include_router(budget_controller.summary_router)
app.include_router(expense_controller.router)
app.include_router(receipt_controller.router)
app.include_router(classification_controller.router)
app.include_router(approval_controller.router)
app.include_router(report_controller.router)
app.include_router(kpi_controller.router)


# HEAD as well as GET: uptime monitors (e.g. UptimeRobot) check with HEAD requests
@app.api_route("/api/health", methods=["GET", "HEAD"], tags=["Health"])
def health_check():
    """System health check endpoint verifying backend connectivity."""
    return {
        "status": "healthy",
        "system": "Liquidio DOST CIT-U",
        "storage_mode": settings.STORAGE_MODE,
        # Set by Render at runtime: shows which commit is live (empty when run elsewhere)
        "commit": os.environ.get("RENDER_GIT_COMMIT", "")[:7],
    }

# Demo mode static file serving:
# Mount static files and handle SPA fallback for non-API routes
FRONTEND_DIST = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist"))

if os.path.exists(FRONTEND_DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(FRONTEND_DIST, "assets")), name="assets")

    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    async def serve_spa(full_path: str):
        # Explicitly do NOT handle API or docs routes; let them 404 or route properly
        if (
            full_path.startswith("api")
            or full_path == "docs"
            or full_path == "redoc"
            or full_path.startswith("openapi")
        ):
            raise HTTPException(status_code=404, detail="Not Found")

        # Resolve the path and refuse anything outside the built SPA (path traversal)
        file_path = os.path.realpath(os.path.join(FRONTEND_DIST, full_path))
        if file_path.startswith(FRONTEND_DIST + os.sep) and os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(FRONTEND_DIST, "index.html"))
