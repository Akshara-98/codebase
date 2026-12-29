import os
from celery import Celery

celery_app = Celery(
    "codebase_tour_guide",
    broker=os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
    backend=os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
)


@celery_app.task(name="analyze_repository_task")
def analyze_repository_task(repo_id: int, config: dict):
    from app import create_app
    from app.services.repository_analyzer import run_repository_analysis

    app = create_app()
    with app.app_context():
        run_repository_analysis(repo_id, config)
    return {"repository_id": repo_id, "status": "completed"}
