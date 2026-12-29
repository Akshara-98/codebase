from app.parsers.base_parser import ParseResult
from app.parsers.python_parser import PythonParser
from app.parsers.javascript_parser import JavaScriptParser, TypeScriptParser
from app.parsers.other_parsers import JavaParser, GoParser, RustParser, CppParser, GenericParser

_PYTHON_PARSER = PythonParser()
_JS_PARSER = JavaScriptParser()
_TS_PARSER = TypeScriptParser()
_JAVA_PARSER = JavaParser()
_GO_PARSER = GoParser()
_RUST_PARSER = RustParser()
_CPP_PARSER = CppParser()
_GENERIC_PARSER = GenericParser()

EXTENSION_PARSERS = {
    ".py": _PYTHON_PARSER,
    ".js": _JS_PARSER,
    ".jsx": _JS_PARSER,
    ".mjs": _JS_PARSER,
    ".cjs": _JS_PARSER,
    ".ts": _TS_PARSER,
    ".tsx": _TS_PARSER,
    ".java": _JAVA_PARSER,
    ".go": _GO_PARSER,
    ".rs": _RUST_PARSER,
    ".c": _CPP_PARSER,
    ".h": _CPP_PARSER,
    ".cpp": _CPP_PARSER,
    ".cc": _CPP_PARSER,
    ".cxx": _CPP_PARSER,
    ".hpp": _CPP_PARSER,
}


def parse_source_file(source_code: str, file_path: str, extension: str, language: str) -> ParseResult:
    parser = EXTENSION_PARSERS.get(extension.lower())
    if parser is None:
        return _GENERIC_PARSER.parse(source_code, file_path, language=language)
    result = parser.parse(source_code, file_path)
    if language and language != "Unknown":
        result.language = language
    return result
