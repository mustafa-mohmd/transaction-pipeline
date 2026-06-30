from fastapi import FastAPI

from app.routers import jobs


def create_app() -> FastAPI:
    app = FastAPI(
        title="AI-Powered Transaction Processing Pipeline",
        version="1.0.0",
    )
    app.include_router(jobs.router)
    return app


app = create_app()
