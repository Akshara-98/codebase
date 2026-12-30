import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

logger = logging.getLogger(__name__)
from app.extensions import db
from app.models import Repository, RepositoryFile, CodeEntity, Dependency, AnalysisResult
from app.parsers import parse_source_file
from app.services.github_service import (
    download_and_extract_repository,
    cleanup_directory,
    fetch_github_metadata,
)
from app.services.language_detector import (
    detect_language,
    is_source_language,
    compute_language_statistics,
    detect_tech_stack,
)
from app.services.dependency_analyzer import _build_lookup_index, resolve_import_target, build_dependency_graph
from app.services.reading_order import generate_reading_order
from app.services.ai_summarizer import generate_architecture_summary, generate_local_file_summary

IGNORED_DIRS = {
    ".git", "node_modules", "__pycache__", "venv", ".venv", "env",
    "dist", "build", "target", "vendor", "coverage", ".pytest_cache",
    ".idea", ".vscode", ".next", ".nuxt",
}

BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".svg", ".pdf",
    ".zip", ".tar", ".gz", ".rar", ".7z", ".exe", ".dll", ".so", ".dylib",
    ".woff", ".woff2", ".ttf", ".eot", ".mp3", ".mp4", ".mov", ".avi",
    ".pyc", ".class", ".o", ".a", ".db", ".sqlite", ".sqlite3",
}


def _update_status(repo: Repository, status: str, message: str, progress: int) -> None:
    repo.analysis_status = status
    repo.status_message = message
    repo.progress_percent = progress
    db.session.commit()


def run_repository_analysis(
    repo_id: int,
    config: dict,
    local_path_override: Optional[str] = None,
    status_cb: Optional[Callable[[str, str, int], None]] = None,
) -> Repository:
    """Execute the full repository analysis pipeline and store results in the database."""
    repo = db.session.get(Repository, repo_id)
    if repo is None:
        raise ValueError(f"Repository {repo_id} not found.")

    def update(status: str, msg: str, pct: int):
        _update_status(repo, status, msg, pct)
        if status_cb:
            status_cb(status, msg, pct)

    clone_dir = None
    try:
        max_files = int(config.get("MAX_FILE_COUNT", 500))
        max_file_bytes = int(config.get("MAX_FILE_SIZE_KB", 500)) * 1024
        gemini_key = config.get("GEMINI_API_KEY", "")
        gemini_model = config.get("GEMINI_MODEL", "gemini-3.8-flash")
        github_token = config.get("GITHUB_TOKEN", "")
        max_ai_files = int(config.get("MAX_AI_FILES", 20))

        # Step 1: Retrieve repository
        if local_path_override:
            root_dir = local_path_override
            update("extracting", "Reading local fixture repository...", 20)
        else:
            update("downloading", "Fetching repository metadata and downloading ZIP archive...", 10)
            parts = repo.repository_url.rstrip("/").split("/")
            owner, name = parts[-2], parts[-1]
            branch_to_use = repo.default_branch if repo.default_branch else None
            try:
                meta = fetch_github_metadata(owner, name, token=github_token)
                repo.description = meta.get("description", "")
                if not branch_to_use:
                    branch_to_use = meta.get("default_branch", "main")
                repo.default_branch = meta.get("default_branch", branch_to_use or "main")
                repo.primary_language = meta.get("language", "Unknown")
                db.session.commit()
            except ValueError:
                pass
            clone_dir, root_dir = download_and_extract_repository(
                owner,
                name,
                branch=branch_to_use,
                token=github_token,
                max_zip_mb=int(config.get("MAX_REPO_SIZE_MB", 100)),
            )

        # Clear any previous analysis artifacts for re-analysis
        RepositoryFile.query.filter_by(repository_id=repo.id).delete()
        Dependency.query.filter_by(repository_id=repo.id).delete()
        AnalysisResult.query.filter_by(repository_id=repo.id).delete()
        db.session.commit()

        # Step 2: Walk directory & collect files
        update("detecting_languages", "Scanning directory structure and detecting languages...", 30)
        file_entries = []
        folders = set()
        for dirpath, dirnames, filenames in os.walk(root_dir):
            dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS and not d.startswith(".")]
            rel_dir = os.path.relpath(dirpath, root_dir).replace("\\", "/")
            if rel_dir != ".":
                folders.add(rel_dir)

            for fname in filenames:
                if len(file_entries) >= max_files:
                    break
                _, ext = os.path.splitext(fname)
                if ext.lower() in BINARY_EXTENSIONS:
                    continue
                full_path = os.path.join(dirpath, fname)
                rel_path = os.path.relpath(full_path, root_dir).replace("\\", "/")
                try:
                    size = os.path.getsize(full_path)
                except OSError:
                    continue
                if size > max_file_bytes:
                    continue

                lang = detect_language(fname)
                file_entries.append({
                    "full_path": full_path,
                    "file_path": rel_path,
                    "file_name": fname,
                    "folder_path": "" if rel_dir == "." else rel_dir,
                    "file_extension": ext.lower(),
                    "file_size": size,
                    "language": lang,
                    "line_count": 0,
                    "parse_status": "pending",
                    "is_entry_point": False,
                })
            if len(file_entries) >= max_files:
                break

        # Step 3: Parse source files concurrently (do not retain full source text in RAM)
        t_parse_start = time.perf_counter()
        update("parsing", f"Parsing {len(file_entries)} files...", 50)
        raw_imports = []
        file_entities_map = {}
        total_functions = 0
        total_classes = 0
        total_source_files = 0

        def _read_and_parse(entry):
            try:
                with open(entry["full_path"], "r", encoding="utf-8", errors="ignore") as fh:
                    source = fh.read()
            except OSError:
                return entry, -1, None
            line_count = source.count("\n") + (1 if source else 0)
            if is_source_language(entry["language"]) and source.strip():
                parsed = parse_source_file(source, entry["file_path"], entry["file_extension"], entry["language"])
                return entry, line_count, parsed
            return entry, line_count, None

        with ThreadPoolExecutor(max_workers=4) as executor:
            for entry, line_count, parsed in executor.map(_read_and_parse, file_entries):
                if line_count < 0:
                    entry["parse_status"] = "error"
                    continue
                entry["line_count"] = line_count

                if parsed is not None:
                    total_source_files += 1
                    entry["parse_status"] = parsed.parse_status
                    entry["is_entry_point"] = parsed.is_entry_point
                    file_entities_map[entry["file_path"]] = parsed.entities

                    for ent in parsed.entities:
                        if ent.entity_type in ("function", "method"):
                            total_functions += 1
                        elif ent.entity_type in ("class", "interface", "struct", "enum"):
                            total_classes += 1

                    for imp in parsed.imports:
                        raw_imports.append((entry["file_path"], imp.module))
                else:
                    entry["parse_status"] = "metadata_only"
                    file_entities_map[entry["file_path"]] = []

        logger.info("Parsed %d files (%d source) in %.2fs", len(file_entries), total_source_files, time.perf_counter() - t_parse_start)

        # Persist RepositoryFile and CodeEntity records
        db_file_map = {}
        for entry in file_entries:
            rf = RepositoryFile(
                repository_id=repo.id,
                file_path=entry["file_path"],
                file_name=entry["file_name"],
                folder_path=entry["folder_path"],
                language=entry["language"],
                file_extension=entry["file_extension"],
                file_size=entry["file_size"],
                line_count=entry["line_count"],
                parse_status=entry["parse_status"],
                is_entry_point=entry["is_entry_point"],
            )
            db.session.add(rf)
            db.session.flush()
            db_file_map[entry["file_path"]] = rf

            for ent in file_entities_map.get(entry["file_path"], []):
                db.session.add(
                    CodeEntity(
                        file_id=rf.id,
                        entity_name=ent.name[:200],
                        entity_type=ent.entity_type,
                        start_line=ent.start_line,
                        end_line=ent.end_line,
                        parameters_json=json.dumps(ent.parameters),
                        inheritance_json=json.dumps(ent.inheritance),
                        description=ent.docstring,
                    )
                )
        db.session.commit()

        # Step 4: Dependency analysis
        update("analyzing_dependencies", "Resolving imports and building dependency graph...", 70)
        by_path, by_stem = _build_lookup_index(file_entries)
        dep_records = []
        unresolved_count = 0

        for src_path, mod in raw_imports:
            status, target = resolve_import_target(src_path, mod, by_path, by_stem)
            if status == "unresolved":
                unresolved_count += 1
            dep_type = "local" if status == "resolved" else ("external" if status == "external" else "unresolved")
            target_path = target["file_path"] if target else None
            dep_records.append({
                "source_path": src_path,
                "target_path": target_path,
                "dependency_name": mod[:300],
                "dependency_type": dep_type,
                "resolution_status": status,
            })
            src_obj = db_file_map.get(src_path)
            tgt_obj = db_file_map.get(target_path) if target_path else None
            if src_obj:
                db.session.add(
                    Dependency(
                        repository_id=repo.id,
                        source_file_id=src_obj.id,
                        target_file_id=tgt_obj.id if tgt_obj else None,
                        dependency_name=mod[:300],
                        dependency_type=dep_type,
                        resolution_status=status,
                    )
                )
        db.session.commit()

        # Step 5: Graph + language stats + reading order
        language_stats = compute_language_statistics(file_entries)
        if language_stats:
            repo.primary_language = next(iter(language_stats.keys()))
        tech_stack = detect_tech_stack([f["file_name"] for f in file_entries], language_stats)
        graph_data = build_dependency_graph(file_entries, dep_records)
        reading_order = generate_reading_order(file_entries, graph_data)

        # Step 6: Single repository-level AI summary + local per-file summaries (no per-file Gemini calls)
        update("generating_summaries", "Generating architecture overview...", 85)
        arch_summary = generate_architecture_summary(
            repo.repository_name,
            repo.description or "",
            language_stats,
            tech_stack,
            reading_order,
            api_key=gemini_key,
            model=gemini_model,
        )

        # Build structured per-file summaries locally to avoid exhausting Gemini quota
        for item in reading_order[:max_ai_files]:
            fp = item["file_path"]
            rf = db_file_map.get(fp)
            if rf and not rf.summary:
                ents = [
                    {"entity_type": e.entity_type, "name": e.name}
                    for e in file_entities_map.get(fp, [])
                ]
                rf.summary = generate_local_file_summary(fp, rf.language, ents)

        # Step 7: Save AnalysisResult
        update("saving", "Saving analysis results...", 95)
        analysis = AnalysisResult(
            repository_id=repo.id,
            total_files=len(file_entries),
            total_folders=len(folders),
            total_source_files=total_source_files,
            total_functions=total_functions,
            total_classes=total_classes,
            total_dependencies=len(graph_data.get("edges", [])),
            unresolved_imports=unresolved_count,
            circular_dependency_count=len(graph_data.get("cycles", [])),
            language_statistics_json=json.dumps(language_stats),
            reading_order_json=json.dumps(reading_order),
            graph_json=json.dumps(graph_data),
            tech_stack_json=json.dumps(tech_stack),
            architecture_summary=arch_summary,
        )
        db.session.add(analysis)
        repo.analysis_status = "completed"
        repo.status_message = "Analysis completed successfully."
        repo.progress_percent = 100
        repo.error_message = None
        db.session.commit()
        return repo

    except Exception as exc:
        db.session.rollback()
        repo = db.session.get(Repository, repo_id)
        if repo:
            repo.analysis_status = "failed"
            repo.status_message = "Analysis failed."
            repo.error_message = str(exc)
            db.session.commit()
        raise
    finally:
        if clone_dir:
            cleanup_directory(clone_dir)
