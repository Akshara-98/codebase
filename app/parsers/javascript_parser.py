import os
import re
from app.parsers.base_parser import BaseParser, ParsedEntity, ParsedImport, ParseResult


def try_tree_sitter_parse(lang_key: str, source_code: str):
    """
    Attempt to obtain a Tree-sitter syntax tree using tree-sitter-language-pack.
    Disabled on low-memory hosts unless ENABLE_TREE_SITTER=true because loading
    multiple native C grammar libraries per request can exceed 512MB RAM.
    """
    if os.environ.get("ENABLE_TREE_SITTER", "false").lower() not in ("true", "1", "yes"):
        return None
    try:
        from tree_sitter_language_pack import get_parser
        parser = get_parser(lang_key)
        return parser.parse(source_code.encode("utf-8", errors="ignore"))
    except Exception:
        return None


class JavaScriptParser(BaseParser):
    language_name = "JavaScript"
    extensions = (".js", ".jsx", ".mjs", ".cjs")

    IMPORT_RE = re.compile(
        r"""(?:import\s+(?:[\s\S]*?\s+from\s+)?['"]([^'"]+)['"]|require\(\s*['"]([^'"]+)['"]\s*\))"""
    )
    CLASS_RE = re.compile(r"^\s*(?:export\s+)?class\s+(\w+)(?:\s+extends\s+(\w+))?", re.MULTILINE)
    FUNC_RE = re.compile(
        r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+(\w+)\s*\(([^)]*)\)",
        re.MULTILINE,
    )
    ARROW_RE = re.compile(
        r"^\s*(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\(([^)]*)\)\s*=>",
        re.MULTILINE,
    )

    def parse(self, source_code: str, file_path: str = "") -> ParseResult:
        result = ParseResult(language=self.language_name)
        if not source_code or not source_code.strip():
            return result

        ts_key = "typescript" if self.language_name == "TypeScript" else "javascript"
        tree = try_tree_sitter_parse(ts_key, source_code)
        result.parse_status = "parsed" if tree is not None else "partial"

        for match in self.IMPORT_RE.finditer(source_code):
            mod = match.group(1) or match.group(2)
            line = source_code[: match.start()].count("\n") + 1
            result.imports.append(ParsedImport(module=mod, is_relative=mod.startswith("."), line=line))

        for match in self.CLASS_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            bases = [match.group(2)] if match.group(2) else []
            result.entities.append(
                ParsedEntity(name=match.group(1), entity_type="class", start_line=line, end_line=line, inheritance=bases)
            )

        for match in self.FUNC_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            params = [p.strip().split(":")[0].strip() for p in match.group(2).split(",") if p.strip()]
            result.entities.append(
                ParsedEntity(name=match.group(1), entity_type="function", start_line=line, end_line=line, parameters=params)
            )

        for match in self.ARROW_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            params = [p.strip().split(":")[0].strip() for p in match.group(2).split(",") if p.strip()]
            result.entities.append(
                ParsedEntity(name=match.group(1), entity_type="function", start_line=line, end_line=line, parameters=params)
            )

        if file_path.endswith(("index.js", "index.ts", "main.js", "main.ts", "server.js", "app.js", "App.jsx", "App.tsx")):
            result.is_entry_point = True

        return result


class TypeScriptParser(JavaScriptParser):
    language_name = "TypeScript"
    extensions = (".ts", ".tsx")

    INTERFACE_RE = re.compile(r"^\s*(?:export\s+)?interface\s+(\w+)(?:\s+extends\s+([\w,\s]+))?", re.MULTILINE)

    def parse(self, source_code: str, file_path: str = "") -> ParseResult:
        result = super().parse(source_code, file_path)
        for match in self.INTERFACE_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            bases = [b.strip() for b in match.group(2).split(",")] if match.group(2) else []
            result.entities.append(
                ParsedEntity(name=match.group(1), entity_type="interface", start_line=line, end_line=line, inheritance=bases)
            )
        return result
