"""The web server: python -m backend.src.main (add --reload while developing)."""

from __future__ import annotations

import sys
from importlib import metadata

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.src.api.routes import admin, auth, channels, plugins, recovery, setups
from backend.src.config import get_settings
from backend.src.exceptions.errors import RequestRateLimited
from backend.src.logger import report_error


def version() -> str:
    """The installed release. A deploy that did not reinstall shows the old number."""
    try:
        return metadata.version("podi")
    except metadata.PackageNotFoundError:
        return "unknown"


def create_app() -> FastAPI:
    app = FastAPI(title="podi API", version=version())
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for router in (auth.router, recovery.router, setups.router, channels.router, plugins.router, admin.router):
        app.include_router(router, prefix="/api")
    app.add_api_route("/api/health", health, methods=["GET"])
    app.add_exception_handler(RequestRateLimited, too_many)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, server_error)
    return app


def too_many(request: Request, exc: RequestRateLimited) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status.HTTP_429_TOO_MANY_REQUESTS,
                        headers={"Retry-After": str(exc.retry_after)})


def server_error(request: Request, exc: Exception) -> JSONResponse:
    """Any error no route handled: saved to the error log, answered as a plain 500."""
    report_error("unhandled API error", exc, f"{request.method} {request.url.path}")
    return JSONResponse({"detail": "Something went wrong on our side"}, status.HTTP_500_INTERNAL_SERVER_ERROR)


def health() -> dict[str, str]:
    return {"status": "ok", "version": version()}


app = create_app()


def serve() -> None:
    import uvicorn

    uvicorn.run("backend.src.main:app", host="127.0.0.1", port=8000, reload="--reload" in sys.argv)


if __name__ == "__main__":
    serve()
