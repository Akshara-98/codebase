import os
from typing import Dict, List

LANGUAGE_EXTENSIONS: Dict[str, str] = {
    ".py": "Python",
    ".java": "Java",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".cs": "C#",
    ".php": "PHP",
    ".go": "Go",
    ".rb": "Ruby",
    ".rs": "Rust",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".swift": "Swift",
    ".dart": "Dart",
    ".scala": "Scala",
    ".lua": "Lua",
    ".r": "R",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sql": "SQL",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".xml": "XML",
    ".md": "Markdown",
    ".toml": "TOML",
}

SOURCE_CODE_LANGUAGES = {
    "Python", "Java", "JavaScript", "TypeScript", "C", "C++", "C#",
    "PHP", "Go", "Ruby", "Rust", "Kotlin", "Swift", "Dart", "Scala", "Lua", "R",
}

MANIFEST_TECH_MAP = {
    "requirements.txt": "Python",
    "pyproject.toml": "Python",
    "package.json": "Node.js / JavaScript",
    "tsconfig.json": "TypeScript",
    "pom.xml": "Java (Maven)",
    "build.gradle": "Java / Kotlin (Gradle)",
    "cargo.toml": "Rust (Cargo)",
    "go.mod": "Go Modules",
    "composer.json": "PHP (Composer)",
    "gemfile": "Ruby (Bundler)",
    "cmakelists.txt": "C/C++ (CMake)",
    "dockerfile": "Docker",
    "docker-compose.yml": "Docker Compose",
    "docker-compose.yaml": "Docker Compose",
}


def detect_language(file_path: str) -> str:
    _, ext = os.path.splitext(file_path)
    return LANGUAGE_EXTENSIONS.get(ext.lower(), "Other")


def is_source_language(language: str) -> bool:
    return language in SOURCE_CODE_LANGUAGES


def compute_language_statistics(files: List[dict]) -> Dict[str, dict]:
    counts: Dict[str, int] = {}
    lines: Dict[str, int] = {}
    for f in files:
        lang = f.get("language", "Other")
        if lang == "Other":
            continue
        counts[lang] = counts.get(lang, 0) + 1
        lines[lang] = lines.get(lang, 0) + int(f.get("line_count", 0))

    total = sum(counts.values()) or 1
    stats = {}
    for lang, count in sorted(counts.items(), key=lambda x: x[1], reverse=True):
        stats[lang] = {
            "files": count,
            "lines": lines[lang],
            "percentage": round((count / total) * 100, 1),
        }
    return stats


def detect_tech_stack(file_names: List[str], language_stats: Dict[str, dict]) -> List[str]:
    stack = []
    lower_names = {n.lower() for n in file_names}
    for manifest, label in MANIFEST_TECH_MAP.items():
        if manifest in lower_names and label not in stack:
            stack.append(label)
    for lang in list(language_stats.keys())[:5]:
        if lang in SOURCE_CODE_LANGUAGES and lang not in stack:
            stack.append(lang)
    return stack
