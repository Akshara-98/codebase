from datetime import datetime, timezone
from app.extensions import db


class Repository(db.Model):
    __tablename__ = "repositories"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    repository_url = db.Column(db.String(500), nullable=False)
    repository_name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    default_branch = db.Column(db.String(100), default="main", nullable=True)
    analysis_status = db.Column(db.String(50), default="pending", nullable=False, index=True)
    status_message = db.Column(db.String(300), default="Queued for analysis", nullable=True)
    progress_percent = db.Column(db.Integer, default=0, nullable=False)
    primary_language = db.Column(db.String(60), nullable=True)
    error_message = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    files = db.relationship(
        "RepositoryFile", backref="repository", lazy="dynamic", cascade="all, delete-orphan"
    )
    dependencies = db.relationship(
        "Dependency", backref="repository", lazy="dynamic", cascade="all, delete-orphan"
    )
    analysis_result = db.relationship(
        "AnalysisResult", backref="repository", uselist=False, cascade="all, delete-orphan"
    )

    def to_dict(self, include_stats: bool = False) -> dict:
        data = {
            "id": self.id,
            "user_id": self.user_id,
            "repository_url": self.repository_url,
            "repository_name": self.repository_name,
            "description": self.description or "",
            "default_branch": self.default_branch or "main",
            "analysis_status": self.analysis_status,
            "status_message": self.status_message or "",
            "progress_percent": self.progress_percent,
            "primary_language": self.primary_language or "Unknown",
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_stats and self.analysis_result:
            data["stats"] = self.analysis_result.to_dict()
        return data
