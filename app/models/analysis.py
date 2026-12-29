import json
from datetime import datetime, timezone
from app.extensions import db


class AnalysisResult(db.Model):
    __tablename__ = "analysis_results"

    id = db.Column(db.Integer, primary_key=True)
    repository_id = db.Column(
        db.Integer, db.ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    total_files = db.Column(db.Integer, default=0, nullable=False)
    total_folders = db.Column(db.Integer, default=0, nullable=False)
    total_source_files = db.Column(db.Integer, default=0, nullable=False)
    total_functions = db.Column(db.Integer, default=0, nullable=False)
    total_classes = db.Column(db.Integer, default=0, nullable=False)
    total_dependencies = db.Column(db.Integer, default=0, nullable=False)
    unresolved_imports = db.Column(db.Integer, default=0, nullable=False)
    circular_dependency_count = db.Column(db.Integer, default=0, nullable=False)
    language_statistics_json = db.Column(db.Text, default="{}", nullable=False)
    reading_order_json = db.Column(db.Text, default="[]", nullable=False)
    graph_json = db.Column(db.Text, default="{}", nullable=False)
    tech_stack_json = db.Column(db.Text, default="[]", nullable=False)
    architecture_summary = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    def _parse_json(self, value: str, fallback):
        try:
            return json.loads(value) if value else fallback
        except (ValueError, TypeError):
            return fallback

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "repository_id": self.repository_id,
            "total_files": self.total_files,
            "total_folders": self.total_folders,
            "total_source_files": self.total_source_files,
            "total_functions": self.total_functions,
            "total_classes": self.total_classes,
            "total_dependencies": self.total_dependencies,
            "unresolved_imports": self.unresolved_imports,
            "circular_dependency_count": self.circular_dependency_count,
            "language_statistics": self._parse_json(self.language_statistics_json, {}),
            "reading_order": self._parse_json(self.reading_order_json, []),
            "graph": self._parse_json(self.graph_json, {"nodes": [], "edges": [], "cycles": []}),
            "tech_stack": self._parse_json(self.tech_stack_json, []),
            "architecture_summary": self.architecture_summary or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
