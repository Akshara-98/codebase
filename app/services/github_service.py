import io
import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse
import requests

GITHUB_URL_RE = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
BRANCH_NAME_RE = re.compile(r"^[A-Za-z0-9._/\-]+$")
ALLOWED_DOWNLOAD_HOSTS = {"api.github.com", "codeload.github.com", "github.com"}

IGNORED_DIRS = {
    ".git", "node_modules", "venv", ".venv", "__pycache__", "pycache",
    "dist", "build", "vendor", "coverage", ".next", "target", ".nuxt",
    ".idea", ".vscode", ".pytest_cache",
}

BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".svg", ".pdf",
    ".zip", ".tar", ".gz", ".rar", ".7z", ".exe", ".dll", ".so", ".dylib",
    ".woff", ".woff2", ".ttf", ".eot", ".mp3", ".mp4", ".mov", ".avi",
    ".pyc", ".class", ".o", ".a", ".db", ".sqlite", ".sqlite3",
}


def _should_skip_member(filename: str) -> bool:
    parts = Path(filename).parts
    # Skip ignored folders anywhere in the archive path
    for part in parts[:-1]:
        if part.lower() in IGNORED_DIRS:
            return True
    _, ext = os.path.splitext(filename)
    if ext.lower() in BINARY_EXTENSIONS:
        return True
    return False


def validate_github_url(url: str) -> Tuple[bool, str, Optional[str], Optional[str]]:
    """
    Validate a GitHub repository URL to prevent SSRF and invalid inputs.
    Returns (is_valid, error_or_normalized_url, owner, repo).
    """
    if not url or not isinstance(url, str):
        return False, "Repository URL is required.", None, None

    cleaned = url.strip().rstrip("/")
    parsed = urlparse(cleaned)

    if parsed.scheme != "https" or parsed.netloc.lower() != "github.com":
        return False, "Only HTTPS URLs on github.com are allowed.", None, None

    if parsed.query or parsed.fragment or "@" in parsed.netloc:
        return False, "URL must not contain credentials, query strings, or fragments.", None, None

    match = GITHUB_URL_RE.match(cleaned)
    if not match:
        return False, "Invalid GitHub repository URL. Expected format: https://github.com/owner/repo", None, None

    owner, repo = match.group(1), match.group(2)
    if ".." in owner or ".." in repo:
        return False, "Invalid repository path.", None, None

    normalized = f"https://github.com/{owner}/{repo}"
    return True, normalized, owner, repo


def validate_branch_name(branch: Optional[str]) -> bool:
    if not branch:
        return True
    if ".." in branch or branch.startswith("/") or branch.endswith("/"):
        return False
    return bool(BRANCH_NAME_RE.match(branch))


def _github_headers(token: str = "") -> Dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Codebase-Tour-Guide/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_github_metadata(owner: str, repo: str, token: str = "") -> Dict[str, str]:
    api_url = f"https://api.github.com/repos/{owner}/{repo}"
    try:
        resp = requests.get(api_url, headers=_github_headers(token), timeout=15)
        if resp.status_code == 404:
            raise ValueError("Repository not found or is private (provide GITHUB_TOKEN for private repos).")
        if resp.status_code == 403:
            raise ValueError("GitHub API rate limit exceeded or access forbidden.")
        if resp.status_code == 401:
            raise ValueError("GitHub authentication failed. Check GITHUB_TOKEN.")
        resp.raise_for_status()
        data = resp.json()
        return {
            "name": data.get("full_name", f"{owner}/{repo}"),
            "description": data.get("description") or "",
            "default_branch": data.get("default_branch") or "main",
            "language": data.get("language") or "Unknown",
            "size_kb": int(data.get("size", 0)),
        }
    except requests.RequestException as exc:
        raise ValueError(f"Failed to contact GitHub API: {exc}")


def safe_extract_zip(
    zip_source,
    dest_dir: str,
    max_extracted_mb: int = 100,
    max_files: int = 2000,
) -> str:
    """
    Safely extract a GitHub ZIP archive (file path or bytes) into dest_dir.
    Skips ignored directories and binary files during extraction to save I/O.
    Prevents Zip Slip (path traversal) and enforces size/file limits.
    Returns the extracted root folder path (GitHub zips wrap files in a single top folder).
    """
    dest_path = Path(dest_dir).resolve()
    max_extracted_bytes = max_extracted_mb * 1024 * 1024
    total_extracted = 0
    extracted_count = 0

    try:
        source = io.BytesIO(zip_source) if isinstance(zip_source, (bytes, bytearray)) else zip_source
        zf = zipfile.ZipFile(source)
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Downloaded file is not a valid ZIP archive: {exc}")

    with zf:
        members = zf.infolist()
        if not members:
            raise ValueError("Repository archive is empty.")

        for info in members:
            if info.is_dir():
                continue

            if _should_skip_member(info.filename):
                continue

            extracted_count += 1
            if extracted_count > max_files:
                break

            target_path = (dest_path / info.filename).resolve()
            if not str(target_path).startswith(str(dest_path) + os.sep):
                raise ValueError(f"Unsafe path detected in archive (Zip Slip blocked): {info.filename}")

            total_extracted += info.file_size
            if total_extracted > max_extracted_bytes:
                raise ValueError(f"Repository exceeds maximum extracted size limit ({max_extracted_mb} MB).")

            target_path.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target_path, "wb") as out:
                shutil.copyfileobj(src, out)

    # GitHub ZIP archives contain a single top-level directory like "repo-main/"
    entries = [p for p in dest_path.iterdir() if p.is_dir()]
    if len(entries) == 1:
        return str(entries[0])
    return str(dest_path)


def download_and_extract_repository(
    owner: str,
    repo: str,
    branch: Optional[str] = None,
    token: str = "",
    max_zip_mb: int = 100,
    max_extracted_mb: int = 150,
    timeout: int = 60,
) -> Tuple[str, str]:
    """
    Stream a GitHub repository ZIP archive directly to a temp file (no Git, low memory)
    and safely extract only relevant source/config files.

    Returns (temp_dir_to_cleanup, extracted_root_dir).
    """
    if branch and not validate_branch_name(branch):
        raise ValueError(f"Invalid branch name: {branch}")

    ref = branch or "HEAD"
    archive_url = f"https://api.github.com/repos/{owner}/{repo}/zipball/{ref}"
    if not token and branch:
        archive_url = f"https://codeload.github.com/{owner}/{repo}/zip/refs/heads/{branch}"

    parsed = urlparse(archive_url)
    if parsed.scheme != "https" or parsed.netloc.lower() not in ALLOWED_DOWNLOAD_HOSTS:
        raise ValueError("Archive download host is not allowed.")

    temp_dir = tempfile.mkdtemp(prefix="ctg_zip_")
    zip_path = os.path.join(temp_dir, "repo.zip")
    try:
        resp = requests.get(
            archive_url,
            headers=_github_headers(token),
            stream=True,
            timeout=(10, timeout),
            allow_redirects=True,
        )
        if resp.status_code == 404:
            raise ValueError(f"Repository or branch '{ref}' not found.")
        if resp.status_code == 403:
            raise ValueError("GitHub rate limit exceeded or access forbidden.")
        resp.raise_for_status()

        # Verify redirect target stayed on approved hosts
        final_host = urlparse(resp.url).netloc.lower()
        if final_host not in ALLOWED_DOWNLOAD_HOSTS:
            raise ValueError(f"Blocked unexpected redirect host: {final_host}")

        max_bytes = max_zip_mb * 1024 * 1024
        downloaded = 0
        with open(zip_path, "wb") as zfile:
            for chunk in resp.iter_content(chunk_size=131072):
                if chunk:
                    downloaded += len(chunk)
                    if downloaded > max_bytes:
                        raise ValueError(f"Repository ZIP exceeds maximum size limit ({max_zip_mb} MB).")
                    zfile.write(chunk)

        extracted_root = safe_extract_zip(zip_path, temp_dir, max_extracted_mb=max_extracted_mb)
        return temp_dir, extracted_root
    except Exception:
        cleanup_directory(temp_dir)
        raise
    finally:
        if os.path.exists(zip_path):
            try:
                os.remove(zip_path)
            except OSError:
                pass


def cleanup_directory(path: str) -> None:
    if path and os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
