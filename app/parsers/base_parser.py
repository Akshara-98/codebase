from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class ParsedEntity:
    name: str
    entity_type: str  # function, class, method, interface, struct, enum
    start_line: int = 1
    end_line: int = 1
    parameters: List[str] = field(default_factory=list)
    inheritance: List[str] = field(default_factory=list)
    docstring: str = ""


@dataclass
class ParsedImport:
    module: str
    alias: str = ""
    is_relative: bool = False
    line: int = 1


@dataclass
class ParseResult:
    language: str
    parse_status: str = "parsed"  # parsed, partial, unsupported, error
    imports: List[ParsedImport] = field(default_factory=list)
    entities: List[ParsedEntity] = field(default_factory=list)
    is_entry_point: bool = False
    error_message: Optional[str] = None


class BaseParser:
    language_name: str = "Unknown"
    extensions: tuple = ()

    def parse(self, source_code: str, file_path: str = "") -> ParseResult:
        raise NotImplementedError
