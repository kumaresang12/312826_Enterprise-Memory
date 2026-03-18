"""
FastAPI application initialization and configuration
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import (
    API_TITLE, API_VERSION, API_DESCRIPTION,
    CORS_ORIGINS, CORS_CREDENTIALS, CORS_METHODS, CORS_HEADERS
)
from database import init_db
from routers import prompts, audit
from schemas import HealthResponse
from datetime import datetime


def create_app() -> FastAPI:
    """
    Create and configure FastAPI application
    
    Returns:
        Configured FastAPI application instance
    """
    app = FastAPI(
        title=API_TITLE,
        version=API_VERSION,
        description=API_DESCRIPTION,
        docs_url="/docs",
        openapi_url="/openapi.json"
    )
    
    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=CORS_CREDENTIALS,
        allow_methods=CORS_METHODS,
        allow_headers=CORS_HEADERS,
    )
    
    # Initialize database tables on startup
    @app.on_event("startup")
    def startup_event():
        init_db()
    
    # Include routers
    app.include_router(prompts.router)
    app.include_router(audit.router)
    
    # Root endpoint
    @app.get("/")
    async def root():
        """API status endpoint"""
        return {
            "status": "running",
            "version": API_VERSION,
            "service": "Memory Spikes - Prompt Versioning",
            "docs": "/docs",
            "openapi": "/openapi.json"
        }
    
    # Health check endpoint
    @app.get("/health", response_model=HealthResponse)
    async def health_check():
        """Health check endpoint"""
        return HealthResponse(
            status="healthy",
            timestamp=datetime.now()
        )
    
    return app


# Create the application
app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
