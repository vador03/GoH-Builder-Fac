from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable


class GoHParseError(ValueError):
    def __init__(self, message: str, line: int, column: int) -> None:
        super().__init__(f"{message} at line {line}, column {column}")
        self.message = message
        self.line = line
        self.column = column


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int
    column: int


@dataclass
class GoHNode:
    kind: str
    value: str = ""
    children: list["GoHNode"] = field(default_factory=list)
    opener: str = ""
    closer: str = ""
    line: int = 1
    column: int = 1

    def head(self) -> str:
        if self.kind != "group" or not self.children:
            return ""
        first = self.children[0]
        return first.value if first.kind in {"atom", "string"} else ""

    def text_value(self, index: int, default: str = "") -> str:
        if self.kind != "group" or index >= len(self.children):
            return default
        child = self.children[index]
        return child.value if child.kind in {"atom", "string"} else default


def tokenize(text: str) -> list[Token]:
    tokens: list[Token] = []
    line = 1
    col = 1
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in " \t\r":
            i += 1
            col += 1
            continue
        if ch == "\n":
            i += 1
            line += 1
            col = 1
            continue
        if ch == ";":
            while i < len(text) and text[i] != "\n":
                i += 1
                col += 1
            continue
        if ch in "{}()":
            tokens.append(Token(ch, ch, line, col))
            i += 1
            col += 1
            continue
        if ch == '"':
            start_line, start_col = line, col
            i += 1
            col += 1
            buf: list[str] = []
            while i < len(text):
                ch = text[i]
                if ch == "\\" and i + 1 < len(text):
                    nxt = text[i + 1]
                    escapes = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}
                    buf.append(escapes.get(nxt, nxt))
                    i += 2
                    col += 2
                    continue
                if ch == '"':
                    i += 1
                    col += 1
                    break
                if ch == "\n":
                    line += 1
                    col = 1
                else:
                    col += 1
                buf.append(ch)
                i += 1
            else:
                raise GoHParseError("Unterminated string", start_line, start_col)
            tokens.append(Token("string", "".join(buf), start_line, start_col))
            continue
        start_line, start_col = line, col
        buf = []
        while i < len(text):
            ch = text[i]
            if ch.isspace() or ch in "{}();":
                break
            buf.append(ch)
            i += 1
            col += 1
        if not buf:
            raise GoHParseError(f"Unexpected character {ch!r}", line, col)
        tokens.append(Token("atom", "".join(buf), start_line, start_col))
    return tokens


class Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.pos = 0

    def parse(self) -> GoHNode:
        root = GoHNode("group", opener="", closer="", line=1, column=1)
        root.children = self._parse_until("")
        return root

    def _parse_until(self, closer: str) -> list[GoHNode]:
        nodes: list[GoHNode] = []
        while self.pos < len(self.tokens):
            token = self.tokens[self.pos]
            if token.kind in {"}", ")"}:
                if token.kind != closer:
                    raise GoHParseError(f"Unexpected closing {token.kind}", token.line, token.column)
                self.pos += 1
                return nodes
            if token.kind in {"{", "("}:
                self.pos += 1
                expected = "}" if token.kind == "{" else ")"
                child = GoHNode(
                    "group",
                    opener=token.kind,
                    closer=expected,
                    line=token.line,
                    column=token.column,
                )
                child.children = self._parse_until(expected)
                nodes.append(child)
                continue
            self.pos += 1
            nodes.append(GoHNode(token.kind, token.value, line=token.line, column=token.column))
        if closer:
            raise GoHParseError(f"Missing closing {closer}", self.tokens[-1].line if self.tokens else 1, 1)
        return nodes


def parse(text: str) -> GoHNode:
    return Parser(tokenize(text)).parse()


def iter_groups(node: GoHNode, head: str | None = None) -> Iterable[GoHNode]:
    if node.kind == "group":
        if head is None or node.head() == head:
            yield node
        for child in node.children:
            yield from iter_groups(child, head)


def find_first_group(node: GoHNode, head: str) -> GoHNode | None:
    for group in iter_groups(node, head):
        return group
    return None


def atom_values(node: GoHNode) -> list[str]:
    values: list[str] = []
    if node.kind in {"atom", "string"}:
        values.append(node.value)
    for child in node.children:
        values.extend(atom_values(child))
    return values


def extract_includes(text: str) -> list[str]:
    root = parse(text)
    includes: list[str] = []
    for group in iter_groups(root):
        if group.head() == "include" and len(group.children) >= 2:
            includes.append(group.children[1].value)
        if group.head() == "from" and len(group.children) >= 2:
            includes.append(group.children[1].value)
    return includes


def validate_balance(text: str) -> list[GoHParseError]:
    try:
        parse(text)
        return []
    except GoHParseError as exc:
        return [exc]
