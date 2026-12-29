from app.extensions import db


class Dependency(db.Model):
    __tablename__ = "dependencies"

    id = db.Column(db.Integer, primary_key=True)
    repository_id = db.Column(
        db.Integer, db.ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_file_id = db.Column(
        db.Integer, db.ForeignKey("repository_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_file_id = db.Column(
        db.Integer, db.ForeignKey("repository_files.id", ondelete="SET NULL"), nullable=True, index=True
    )
    dependency_name = db.Column(db.String(300), nullable=False)
    dependency_type = db.Column(db.String(40), nullable=False)  # local, external, inferred
    resolution_status = db.Column(db.String(40), nullable=False)  # resolved, external, unresolved

    source_file = db.relationship("RepositoryFile", foreign_keys=[source_file_id])
    target_file = db.relationship("RepositoryFile", foreign_keys=[target_file_id])

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "repository_id": self.repository_id,
            "source_file_id": self.source_file_id,
            "target_file_id": self.target_file_id,
            "source_path": self.source_file.file_path if self.source_file else None,
            "target_path": self.target_file.file_path if self.target_file else None,
            "dependency_name": self.dependency_name,
            "dependency_type": self.dependency_type,
            "resolution_status": self.resolution_status,
        }
