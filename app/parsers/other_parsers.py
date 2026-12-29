import re
from app.parsers.base_parser import BaseParser, ParsedEntity, ParsedImport, ParseResult
from app.parsers.javascript_parser import try_tree_sitter_parse


class JavaParser(BaseParser):
    language_name = "Java"
    extensions = (".java",)

    IMPORT_RE = re.compile(r"^\s*import\s+(?:static\s+)?([\w.*]+)\s*;", re.MULTILINE)
    CLASS_RE = re.compile(
        r"^\s*(?:public\s+|private\s+|protected\s+)?(?:abstract\s+|final\s+)?(class|interface|enum)\s+(\w+)(?:\s+extends\s+(\w+))?",
        re.MULTILINE,
    )
    METHOD_RE = re.compile(
        r"^\s*(?:public|private|protected)\s+(?:static\s+)?(?:final\s+)?[\w<>\[\]]+\s+(\w+)\s*\(([^)]*)\)",
        re.MULTILINE,
    )

    def parse(self, source_code: str, file_path: str = "") -> ParseResult:
        result = ParseResult(language=self.language_name)
        if not source_code or not source_code.strip():
            return result

        tree = try_tree_sitter_parse("java", source_code)
        result.parse_status = "parsed" if tree is not None else "partial"

        for match in self.IMPORT_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            result.imports.append(ParsedImport(module=match.group(1), line=line))

        for match in self.CLASS_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            bases = [match.group(3)] if match.group(3) else []
            result.entities.append(
                ParsedEntity(name=match.group(2), entity_type=match.group(1), start_line=line, end_line=line, inheritance=bases)
            )

        for match in self.METHOD_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            params = [p.strip().split()[-1] for p in match.group(2).split(",") if p.strip()]
            result.entities.append(
                ParsedEntity(name=match.group(1), entity_type="method", start_line=line, end_line=line, parameters=params)
            )

        if "public static void main(" in source_code or "@SpringBootApplication" in source_code:
            result.is_entry_point = True

        return result


class GoParser(BaseParser):
    language_name = "Go"
    extensions = (".go",)

    SINGLE_IMPORT_RE = re.compile(r'^\s*import\s+"([^"]+)"', re.MULTILINE)
    BLOCK_IMPORT_RE = re.compile(r'import\s*\(([\s\S]*?)\)')
    FUNC_RE = re.compile(r"^\s*func\s+(?:\([^)]+\)\s+)?(\w+)\s*\(([^)]*)\)", re.MULTILINE)
    STRUCT_RE = re.compile(r"^\s*type\s+(\w+)\s+(struct|interface)\b", re.MULTILINE)

    def parse(self, source_code: str, file_path: str = "") -> ParseResult:
        result = ParseResult(language=self.language_name)
        if not source_code or not source_code.strip():
            return result

        tree = try_tree_sitter_parse("go", source_code)
        result.parse_status = "parsed" if tree is not None else "partial"

        for match in self.SINGLE_IMPORT_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            result.imports.append(ParsedImport(module=match.group(1), line=line))

        for block in self.BLOCK_IMPORT_RE.finditer(source_code):
            for mod in re.findall(r'"([^"]+)"', block.group(1)):
                line = source_code[: block.start()].count("\n") + 1
                result.imports.append(ParsedImport(module=mod, line=line))

        for match in self.STRUCT_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            result.entities.append(ParsedEntity(name=match.group(1), entity_type=match.group(2), start_line=line, end_line=line))

        for match in self.FUNC_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            params = [p.strip() for p in match.group(2).split(",") if p.strip()]
            result.entities.append(ParsedEntity(name=match.group(1), entity_type="function", start_line=line, end_line=line, parameters=params))

        if re.search(r"^\s*package\s+main\b", source_code, re.MULTILINE) and "func main(" in source_code:
            result.is_entry_point = True

        return result


class RustParser(BaseParser):
    language_name = "Rust"
    extensions = (".rs",)

    USE_RE = re.compile(r"^\s*use\s+([\w:{}*,\s]+);", re.MULTILINE)
    FN_RE = re.compile(r"^\s*(?:pub\s+)?(?:async\s+)?fn\s+(\w+)\s*\(([^)]*)\)", re.MULTILINE)
    STRUCT_RE = re.compile(r"^\s*(?:pub\s+)?(struct|enum|trait)\s+(\w+)", re.MULTILINE)

    def parse(self, source_code: str, file_path: str = "") -> ParseResult:
        result = ParseResult(language=self.language_name)
        if not source_code or not source_code.strip():
            return result

        tree = try_tree_sitter_parse("rust", source_code)
        result.parse_status = "parsed" if tree is not None else "partial"

        for match in self.USE_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            result.imports.append(ParsedImport(module=match.group(1).strip(), line=line))

        for match in self.STRUCT_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            result.entities.append(ParsedEntity(name=match.group(2), entity_type=match.group(1), start_line=line, end_line=line))

        for match in self.FN_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            params = [p.strip() for p in match.group(2).split(",") if p.strip()]
            result.entities.append(ParsedEntity(name=match.group(1), entity_type="function", start_line=line, end_line=line, parameters=params))

        if "fn main(" in source_code:
            result.is_entry_point = True

        return result


class CppParser(BaseParser):
    language_name = "C++"
    extensions = (".c", ".h", ".cpp", ".cc", ".cxx", ".hpp")

    INCLUDE_RE = re.compile(r'^\s*#include\s+[<"]([^>"]+)[>"]', re.MULTILINE)
    CLASS_RE = re.compile(r"^\s*(?:class|struct)\s+(\w+)(?:\s*:\s*public\s+(\w+))?", re.MULTILINE)
    FUNC_RE = re.compile(r"^\s*[\w:*&<>]+\s+(\w+)\s*\(([^)]*)\)\s*\{", re.MULTILINE)

    def parse(self, source_code: str, file_path: str = "") -> ParseResult:
        lang = "C" if file_path.endswith((".c", ".h")) else "C++"
        result = ParseResult(language=lang)
        if not source_code or not source_code.strip():
            return result

        tree = try_tree_sitter_parse("c" if lang == "C" else "cpp", source_code)
        result.parse_status = "parsed" if tree is not None else "partial"

        for match in self.INCLUDE_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            result.imports.append(ParsedImport(module=match.group(1), line=line))

        for match in self.CLASS_RE.finditer(source_code):
            line = source_code[: match.start()].count("\n") + 1
            bases = [match.group(2)] if match.group(2) else []
            result.entities.append(ParsedEntity(name=match.group(1), entity_type="class", start_line=line, end_line=line, inheritance=bases))

        for match in self.FUNC_RE.finditer(source_code):
            name = match.group(1)
            if name in ("if", "for", "while", "switch", "catch"):
                continue
            line = source_code[: match.start()].count("\n") + 1
            params = [p.strip() for p in match.group(2).split(",") if p.strip()]
            result.entities.append(ParsedEntity(name=name, entity_type="function", start_line=line, end_line=line, parameters=params))

        if re.search(r"\bint\s+main\s*\(", source_code):
            result.is_entry_point = True

        return result


class GenericParser(BaseParser):
    language_name = "Unknown"

    def parse(self, source_code: str, file_path: str = "", language: str = "Unknown") -> ParseResult:
        return ParseResult(language=language, parse_status="unsupported")
