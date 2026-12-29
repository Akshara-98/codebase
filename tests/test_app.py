import os
import tempfile
import shutil
import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.models import User, Repository
from app.services.github_service import validate_github_url
from app.services.language_detector import detect_language
from app.services.repository_analyzer import run_repository_analysis
from app.parsers import parse_source_file


@pytest.fixture
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def test_index_serves_html(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"Codebase Tour Guide" in resp.data


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"


def test_auth_flow(client):
    # Register
    r = client.post("/api/register", json={
        "username": "testdev",
        "email": "test@example.com",
        "password": "password123",
    })
    assert r.status_code == 201
    assert r.get_json()["user"]["email"] == "test@example.com"

    # Duplicate email blocked
    r2 = client.post("/api/register", json={
        "username": "testdev2",
        "email": "test@example.com",
        "password": "password123",
    })
    assert r2.status_code == 409

    # /api/me returns authenticated user
    me = client.get("/api/me")
    assert me.get_json()["authenticated"] is True

    # Logout
    client.post("/api/logout")
    assert client.get("/api/me").get_json()["authenticated"] is False

    # Login
    login = client.post("/api/login", json={
        "email": "test@example.com",
        "password": "password123",
    })
    assert login.status_code == 200


def test_github_url_validation():
    ok, norm, owner, repo = validate_github_url("https://github.com/pallets/flask")
    assert ok is True
    assert owner == "pallets"
    assert repo == "flask"
    assert norm == "https://github.com/pallets/flask"

    bad_urls = [
        "http://github.com/pallets/flask",
        "https://evil.com/pallets/flask",
        "https://github.com/pallets/flask?foo=bar",
        "not-a-url",
    ]
    for url in bad_urls:
        valid, _, _, _ = validate_github_url(url)
        assert valid is False


def test_language_detection_and_parsers():
    assert detect_language("app.py") == "Python"
    assert detect_language("index.tsx") == "TypeScript"
    assert detect_language("Main.java") == "Java"
    assert detect_language("main.go") == "Go"
    assert detect_language("lib.rs") == "Rust"

    py_res = parse_source_file(
        "import os\nclass App:\n    def run(self):\n        pass\nif __name__ == '__main__':\n    App().run()\n",
        "app.py", ".py", "Python",
    )
    assert py_res.parse_status == "parsed"
    assert py_res.is_entry_point is True
    assert any(e.name == "App" for e in py_res.entities)

    js_res = parse_source_file(
        "import helper from './helper';\nexport function greet(name) { return helper(name); }\n",
        "index.js", ".js", "JavaScript",
    )
    assert any(i.module == "./helper" for i in js_res.imports)
    assert any(e.name == "greet" for e in js_res.entities)


def test_full_local_fixture_analysis(app):
    tmp = tempfile.mkdtemp(prefix="ctg_test_")
    try:
        with open(os.path.join(tmp, "app.py"), "w", encoding="utf-8") as f:
            f.write("from .utils import greet\nif __name__ == '__main__':\n    print(greet('world'))\n")
        with open(os.path.join(tmp, "utils.py"), "w", encoding="utf-8") as f:
            f.write("def greet(name):\n    return f'Hello {name}'\n")
        with open(os.path.join(tmp, "index.js"), "w", encoding="utf-8") as f:
            f.write("function initApp() { return true; }\n")

        with app.app_context():
            u = User(username="u1", email="u1@example.com")
            u.set_password("secret123")
            db.session.add(u)
            db.session.commit()

            repo = Repository(
                user_id=u.id,
                repository_url="https://github.com/example/fixture",
                repository_name="example/fixture",
            )
            db.session.add(repo)
            db.session.commit()

            run_repository_analysis(repo.id, {"MAX_FILE_COUNT": 50, "MAX_FILE_SIZE_KB": 100}, local_path_override=tmp)
            db.session.refresh(repo)

            assert repo.analysis_status == "completed"
            assert repo.analysis_result is not None
            stats = repo.analysis_result.to_dict()
            assert stats["total_files"] == 3
            assert stats["total_source_files"] == 3
            assert stats["total_dependencies"] == 1
            assert len(stats["reading_order"]) == 3
            assert "Python" in stats["language_statistics"]
            assert "JavaScript" in stats["language_statistics"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_safe_zip_extraction_and_zip_slip_block():
    import io
    import zipfile
    from app.services.github_service import safe_extract_zip, validate_branch_name

    assert validate_branch_name("main") is True
    assert validate_branch_name("feature/my-branch") is True
    assert validate_branch_name("../evil") is False

    # Valid GitHub-style zip archive
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("owner-repo-abc123/app.py", "print('hello')\n")
    tmp = tempfile.mkdtemp(prefix="ctg_zip_test_")
    try:
        root = safe_extract_zip(buf.getvalue(), tmp)
        assert os.path.isfile(os.path.join(root, "app.py"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # Zip Slip attempt must be rejected
    evil_buf = io.BytesIO()
    with zipfile.ZipFile(evil_buf, "w") as zf:
        zf.writestr("../../evil.txt", "pwned")
    tmp2 = tempfile.mkdtemp(prefix="ctg_zip_evil_")
    try:
        with pytest.raises(ValueError, match="Zip Slip"):
            safe_extract_zip(evil_buf.getvalue(), tmp2)
    finally:
        shutil.rmtree(tmp2, ignore_errors=True)

