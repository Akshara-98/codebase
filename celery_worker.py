from dotenv import load_dotenv

load_dotenv()

from app.tasks.analysis_tasks import celery_app  # noqa: F401
