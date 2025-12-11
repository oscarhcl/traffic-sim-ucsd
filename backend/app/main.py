from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.api.routes import parking, simulation, network, health
from app.api.websocket import simulation_ws

settings = get_settings()

app = FastAPI(
    title="UCSD Traffic Simulation API",
    description="Traffic simulation and parking prediction for UCSD campus",
    version="1.0.0",
)

# CORS middleware for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(health.router, prefix="/api/v1", tags=["health"])
app.include_router(parking.router, prefix="/api/v1/parking", tags=["parking"])
app.include_router(simulation.router, prefix="/api/v1/simulation", tags=["simulation"])
app.include_router(network.router, prefix="/api/v1/network", tags=["network"])

# WebSocket endpoint
app.include_router(simulation_ws.router, tags=["websocket"])


@app.get("/")
async def root():
    return {
        "message": "UCSD Traffic Simulation API",
        "docs": "/docs",
        "health": "/api/v1/health",
    }
