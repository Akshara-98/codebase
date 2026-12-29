import ast
from app.parsers.base_parser import BaseParser, ParsedEntity, ParsedImport, ParseResult


class PythonParser(BaseParser):
    language_name = "Python"
    extensions = (".py",)

    def parse(self, source_code: str, file_path: str = "") -> ParseResult:
        result = ParseResult(language=self.language_name)
        if not source_code or not source_code.strip():
            result.parse_status = "parsed"
            return result

        try:
            tree = ast.parse(source_code, filename=file_path or "<unknown>")
        except SyntaxError as exc:
            result.parse_status = "error"
            result.error_message = f"Syntax error at line {exc.lineno}: {exc.msg}"
            return result
        except Exception as exc:
            result.parse_status = "error"
            result.error_message = str(exc)
            return result

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    result.imports.append(
                        ParsedImport(module=alias.name, alias=alias.asname or "", line=node.lineno)
                    )
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if node.level > 0:
                    mod = ("." * node.level) + mod
                result.imports.append(
                    ParsedImport(module=mod, is_relative=node.level > 0, line=node.lineno)
                )

        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                bases = [ast.unparse(b) if hasattr(ast, "unparse") else getattr(b, "id", "") for b in node.bases]
                doc = ast.get_docstring(node) or ""
                result.entities.append(
                    ParsedEntity(
                        name=node.name,
                        entity_type="class",
                        start_line=node.lineno,
                        end_line=getattr(node, "end_lineno", node.lineno),
                        inheritance=[b for b in bases if b],
                        docstring=doc[:400],
                    )
                )
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        params = [a.arg for a in item.args.args]
                        mdoc = ast.get_docstring(item) or ""
                        result.entities.append(
                            ParsedEntity(
                                name=f"{node.name}.{item.name}",
                                entity_type="method",
                                start_line=item.lineno,
                                end_line=getattr(item, "end_lineno", item.lineno),
                                parameters=params,
                                docstring=mdoc[:300],
                            )
                        )
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                params = [a.arg for a in node.args.args]
                doc = ast.get_docstring(node) or ""
                result.entities.append(
                    ParsedEntity(
                        name=node.name,
                        entity_type="function",
                        start_line=node.lineno,
                        end_line=getattr(node, "end_lineno", node.lineno),
                        parameters=params,
                        docstring=doc[:400],
                    )
                )
            elif isinstance(node, ast.If):
                test_src = ast.unparse(node.test) if hasattr(ast, "unparse") else ""
                if "__name__" in test_src and "__main__" in test_src:
                    result.is_entry_point = True

        # Detect Flask / FastAPI / Django app entry patterns
        lower_src = source_code.lower()
        if ("flask(__name__)" in lower_src or "fastapi(" in lower_src or "if __name__" in lower_src) and (
            file_path.endswith(("app.py", "main.py", "run.py", "wsgi.py", "manage.py", "server.py"))
        ):
            result.is_entry_point = True

        return result
