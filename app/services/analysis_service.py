"""Public entry point for the repository analysis pipeline."""
from app.services.repository_analyzer import run_repository_analysis

__all__ = ["run_repository_analysis"]
