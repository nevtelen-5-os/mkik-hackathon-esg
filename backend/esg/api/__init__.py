"""HTTP API (A szerep). Indítás: uvicorn esg.api:app --port 8000"""
from .szerver import app

__all__ = ["app"]
