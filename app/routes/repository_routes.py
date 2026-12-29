from flask import Blueprint, current_app, jsonify, request
from app.extensions import db
from app.models import Repository, RepositoryFile, CodeEntity, Dependency
from app.routes.auth_routes import login_required, get_current_user
from app.services.github_service import validate_github_url
from app.services.repository_analyzer import run_repository_analysis

repo_bp = Blueprint("repositories", __name__, url_prefix="/api")


def _get_owned_repo(repo_id: int):
    user = get_current_user()
    repo = db.session.get(Repository, repo_id)
    if not repo or repo.user_id != user.id:
        return None
    return repo


@repo_bp.route("/repositories", methods=["GET"])
@login_required
def list_repositories():
    user = get_current_user()
    repos = (
        Repository.query.filter_by(user_id=user.id)
        .order_by(Repository.created_at.desc())
        .all()
    )
    return jsonify({"repositories": [r.to_dict(include_stats=False) for r in repos]}), 200


@repo_bp.route("/repositories/analyze", methods=["POST"])
@login_required
def analyze_repository():
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    raw_url = data.get("repository_url", "")
    branch = (data.get("branch") or "").strip() or None

    is_valid, result, owner, name = validate_github_url(raw_url)
    if not is_valid:
        return jsonify({"error": result}), 400

    repo = Repository(
        user_id=user.id,
        repository_url=result,
        repository_name=f"{owner}/{name}",
        default_branch=branch or "main",
        analysis_status="pending",
        status_message="Queued for analysis...",
        progress_percent=5,
    )
    db.session.add(repo)
    db.session.commit()

    config = {
        "MAX_FILE_COUNT": current_app.config.get("MAX_FILE_COUNT", 500),
        "MAX_FILE_SIZE_KB": current_app.config.get("MAX_FILE_SIZE_KB", 500),
        "MAX_AI_FILES": current_app.config.get("MAX_AI_FILES", 20),
        "GEMINI_API_KEY": current_app.config.get("GEMINI_API_KEY", ""),
        "GEMINI_MODEL": current_app.config.get("GEMINI_MODEL", "gemini-3.8-flash"),
        "GITHUB_TOKEN": current_app.config.get("GITHUB_TOKEN", ""),
    }

    if current_app.config.get("CELERY_ENABLED"):
        try:
            from app.tasks.analysis_tasks import analyze_repository_task
            analyze_repository_task.delay(repo.id, config)
            return jsonify({"message": "Analysis queued.", "repository": repo.to_dict()}), 202
        except Exception:
            # Fall back to synchronous execution if broker is unreachable
            pass

    try:
        run_repository_analysis(repo.id, config)
        db.session.refresh(repo)
        return jsonify({"message": "Analysis completed.", "repository": repo.to_dict(include_stats=True)}), 201
    except Exception as exc:
        db.session.refresh(repo)
        return jsonify({"error": str(exc), "repository": repo.to_dict()}), 500


@repo_bp.route("/repositories/<int:repo_id>", methods=["GET"])
@login_required
def get_repository(repo_id: int):
    repo = _get_owned_repo(repo_id)
    if not repo:
        return jsonify({"error": "Repository not found."}), 404
    return jsonify({"repository": repo.to_dict(include_stats=True)}), 200


@repo_bp.route("/repositories/<int:repo_id>", methods=["DELETE"])
@login_required
def delete_repository(repo_id: int):
    repo = _get_owned_repo(repo_id)
    if not repo:
        return jsonify({"error": "Repository not found."}), 404
    db.session.delete(repo)
    db.session.commit()
    return jsonify({"message": "Repository deleted."}), 200


@repo_bp.route("/repositories/<int:repo_id>/status", methods=["GET"])
@login_required
def get_status(repo_id: int):
    repo = _get_owned_repo(repo_id)
    if not repo:
        return jsonify({"error": "Repository not found."}), 404
    return jsonify({
        "id": repo.id,
        "status": repo.analysis_status,
        "message": repo.status_message,
        "progress_percent": repo.progress_percent,
        "error_message": repo.error_message,
    }), 200


@repo_bp.route("/repositories/<int:repo_id>/overview", methods=["GET"])
@login_required
def get_overview(repo_id: int):
    repo = _get_owned_repo(repo_id)
    if not repo:
        return jsonify({"error": "Repository not found."}), 404
    if not repo.analysis_result:
        return jsonify({"error": "Analysis results not yet available."}), 404
    return jsonify({
        "repository": repo.to_dict(),
        "overview": repo.analysis_result.to_dict(),
    }), 200


@repo_bp.route("/repositories/<int:repo_id>/languages", methods=["GET"])
@login_required
def get_languages(repo_id: int):
    repo = _get_owned_repo(repo_id)
    if not repo or not repo.analysis_result:
        return jsonify({"error": "Not found."}), 404
    return jsonify({"languages": repo.analysis_result.to_dict()["language_statistics"]}), 200


@repo_bp.route("/repositories/<int:repo_id>/dependencies", methods=["GET"])
@login_required
def get_dependencies(repo_id: int):
    repo = _get_owned_repo(repo_id)
    if not repo or not repo.analysis_result:
        return jsonify({"error": "Not found."}), 404
    graph = repo.analysis_result.to_dict()["graph"]
    external_deps = [
        d.to_dict()
        for d in Dependency.query.filter_by(repository_id=repo.id, resolution_status="external").limit(100).all()
    ]
    return jsonify({"graph": graph, "external_dependencies": external_deps}), 200


@repo_bp.route("/repositories/<int:repo_id>/reading-order", methods=["GET"])
@login_required
def get_reading_order(repo_id: int):
    repo = _get_owned_repo(repo_id)
    if not repo or not repo.analysis_result:
        return jsonify({"error": "Not found."}), 404
    return jsonify({"reading_order": repo.analysis_result.to_dict()["reading_order"]}), 200


@repo_bp.route("/repositories/<int:repo_id>/files", methods=["GET"])
@login_required
def get_files(repo_id: int):
    repo = _get_owned_repo(repo_id)
    if not repo:
        return jsonify({"error": "Repository not found."}), 404
    lang = request.args.get("language")
    q = RepositoryFile.query.filter_by(repository_id=repo.id)
    if lang:
        q = q.filter_by(language=lang)
    files = q.order_by(RepositoryFile.file_path.asc()).all()
    return jsonify({"files": [f.to_dict() for f in files]}), 200


@repo_bp.route("/repositories/<int:repo_id>/structure", methods=["GET"])
@login_required
def get_structure(repo_id: int):
    repo = _get_owned_repo(repo_id)
    if not repo:
        return jsonify({"error": "Repository not found."}), 404
    files = RepositoryFile.query.filter_by(repository_id=repo.id).order_by(RepositoryFile.file_path.asc()).all()
    structure = []
    for f in files:
        entities = [e.to_dict() for e in CodeEntity.query.filter_by(file_id=f.id).order_by(CodeEntity.start_line.asc()).all()]
        imports = [d.to_dict() for d in Dependency.query.filter_by(source_file_id=f.id).all()]
        structure.append({
            "file_id": f.id,
            "file_path": f.file_path,
            "language": f.language,
            "entities": entities,
            "imports": imports,
        })
    return jsonify({"repository_id": repo.id, "structure": structure}), 200


@repo_bp.route("/files/<int:file_id>", methods=["GET"])
@login_required
def get_file_details(file_id: int):
    user = get_current_user()
    rf = db.session.get(RepositoryFile, file_id)
    if not rf or rf.repository.user_id != user.id:
        return jsonify({"error": "File not found."}), 404
    incoming = [d.to_dict() for d in Dependency.query.filter_by(target_file_id=rf.id).all()]
    outgoing = [d.to_dict() for d in Dependency.query.filter_by(source_file_id=rf.id).all()]
    data = rf.to_dict(include_entities=True)
    data["incoming_dependencies"] = incoming
    data["outgoing_dependencies"] = outgoing
    return jsonify({"file": data}), 200


@repo_bp.route("/files/<int:file_id>/summary", methods=["GET"])
@login_required
def get_file_summary(file_id: int):
    user = get_current_user()
    rf = db.session.get(RepositoryFile, file_id)
    if not rf or rf.repository.user_id != user.id:
        return jsonify({"error": "File not found."}), 404
    return jsonify({"file_id": rf.id, "file_path": rf.file_path, "summary": rf.summary or "No summary generated yet."}), 200


@repo_bp.route("/files/<int:file_id>/entities", methods=["GET"])
@login_required
def get_file_entities(file_id: int):
    user = get_current_user()
    rf = db.session.get(RepositoryFile, file_id)
    if not rf or rf.repository.user_id != user.id:
        return jsonify({"error": "File not found."}), 404
    entities = CodeEntity.query.filter_by(file_id=rf.id).order_by(CodeEntity.start_line.asc()).all()
    return jsonify({"entities": [e.to_dict() for e in entities]}), 200
