import json
from app.extensions import db


class RepositoryFile(db.Model):
    __tablename__ = "repository_files"
    __table_args__ = (
        db.UniqueConstraint("repository_id", "file_path", name="uq_repo_file_path"),
    )

    id = db.Column(db.Integer, primary_key=True)
    repository_id = db.Column(
        db.Integer, db.ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_path = db.Column(db.String(600), nullable=False)
    file_name = db.Column(db.String(255), nullable=False)
    folder_path = db.Column(db.String(500), default="", nullable=False)
    language = db.Column(db.String(60), default="Unknown", nullable=False, index=True)
    file_extension = db.Column(db.String(30), default="", nullable=False)
    file_size = db.Column(db.Integer, default=0, nullable=False)
    line_count = db.Column(db.Integer, default=0, nullable=False)
    parse_status = db.Column(db.String(40), default="pending", nullable=False)
    is_entry_point = db.Column(db.Boolean, default=False, nullable=False)
    summary = db.Column(db.Text, nullable=True)

    entities = db.relationship(
        "CodeEntity", backref="file", lazy="dynamic", cascade="all, delete-orphan"
    )

    def to_dict(self, include_entities: bool = False) -> dict:
        data = {
            "id": self.id,
            "repository_id": self.repository_id,
            "file_path": self.file_path,
            "file_name": self.file_name,
            "folder_path": self.folder_path,
            "language": self.language,
            "file_extension": self.file_extension,
            "file_size": self.file_size,
            "line_count": self.line_count,
            "parse_status": self.parse_status,
            "is_entry_point": self.is_entry_point,
            "summary": self.summary,
        }
        if include_entities:
            data["entities"] = [e.to_dict() for e in self.entities.all()]
        return data


class CodeEntity(db.Model):
    __tablename__ = "code_entities"

    id = db.Column(db.Integer, primary_key=True)
    file_id = db.Column(
        db.Integer, db.ForeignKey("repository_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entity_name = db.Column(db.String(200), nullable=False)
    entity_type = db.Column(db.String(50), nullable=False, index=True)  # function, class, method, interface, struct
    start_line = db.Column(db.Integer, nullable=True)
    end_line = db.Column(db.Integer, nullable=True)
    parameters_json = db.Column(db.Text, default="[]", nullable=True)
    inheritance_json = db.Column(db.Text, default="[]", nullable=True)
    description = db.Column(db.Text, nullable=True)

    def to_dict(self) -> dict:
        try:
            params = json.loads(self.parameters_json or "[]")
        except (ValueError, TypeError):
            params = []
        try:
            bases = json.loads(self.inheritance_json or "[]")
        except (ValueError, TypeError):
            bases = []
        return {
            "id": self.id,
            "file_id": self.file_id,
            "entity_name": self.entity_name,
            "entity_type": self.entity_type,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "parameters": params,
            "inheritance": bases,
            "description": self.description or "",
        }
