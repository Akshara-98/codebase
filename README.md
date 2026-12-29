# Codebase Tour Guide

Multi-language AI-powered GitHub repository understanding and developer onboarding platform.

## Features
- **Real GitHub Integration**: Shallow-clones public repositories dynamically (no static datasets required).
- **Multi-Language Support**: Python, Java, JavaScript, TypeScript, C, C++, C#, PHP, Go, Ruby, Rust, Kotlin, Swift, Dart, Scala, Lua, R, plus metadata detection for HTML, CSS, SCSS, SQL, JSON, YAML, XML, Markdown, and TOML.
- **Modular Parsing Engine**: Python AST + Tree-sitter integration (`tree-sitter-language-pack`) with graceful fallback.
- **Dependency Graph Analysis**: NetworkX directed graph with local import resolution, circular dependency detection, and interactive Cytoscape.js visualization.
- **Intelligent Reading Order**: Scores files using entry-point detection, architectural conventions, and dependency centrality.
- **Gemini AI Integration**: Generates architecture overviews and file summaries using the `google-genai` SDK with graceful fallback when `GEMINI_API_KEY` is unset.
- **Single-File SPA Frontend**: All HTML, CSS, and JavaScript live in `app/templates/index.html`.
- **Secure Authentication**: Werkzeug password hashing, session management, and per-user repository ownership.

## Quick Start (Local)
```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
python run.py
```
Open `http://127.0.0.1:5000` in your browser.

## Testing
```bash
pytest -v
```

## Deployment (Render)
Use the included `render.yaml` and `Procfile` to deploy the Flask web service with Gunicorn and Render PostgreSQL.
