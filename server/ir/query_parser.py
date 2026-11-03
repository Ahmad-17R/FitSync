"""Query parser shared by the fuzzy and extended Boolean models.

``boolean.py`` evaluates sets while it parses, which suits the classic Boolean
model but cannot be reused by a model that combines *degrees* of membership.
This parser builds a small tree instead, and each model walks it its own way:
the fuzzy model with min / max / 1 − x, the extended Boolean model with set
intersection / union / complement.

Grammar — the same as ``boolean.py`` (precedence NOT > AND > OR, parentheses):

    expr  := and ( OR and )*
    and   := unary ( [AND] unary )*        adjacent terms mean AND
    unary := NOT unary | atom
    atom  := ( expr ) | word | field:word

Nodes:
    ("term", field | None, [stems], text)   a word, possibly field-scoped
    ("not", node)
    ("and", [node, ...])
    ("or",  [node, ...])

A word that is only a stopword ("the") parses to ``None`` and drops out of the
AND / OR around it, rather than matching everything or nothing.
"""

import re

from .index import FIELDS
from .text import preprocess

_TOKEN_RE = re.compile(r"\(|\)|[^\s()]+")
_OPERATORS = {"AND", "OR", "NOT"}


class _Parser:
    def __init__(self, query: str):
        self.tokens = _TOKEN_RE.findall(query)
        self.pos = 0

    def peek(self) -> str | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def take(self) -> str:
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def parse(self):
        if not self.tokens:
            return None
        node = self.expr()
        if self.peek() is not None:
            raise ValueError(f"Unexpected '{self.peek()}' in query")
        return node

    def expr(self):
        parts = [self.and_()]
        while self.peek() is not None and self.peek().upper() == "OR":
            self.take()
            parts.append(self.and_())
        return _join("or", parts)

    def and_(self):
        parts = [self.unary()]
        while True:
            nxt = self.peek()
            if nxt is None or nxt == ")" or nxt.upper() == "OR":
                return _join("and", parts)
            if nxt.upper() == "AND":
                self.take()
            parts.append(self.unary())

    def unary(self):
        nxt = self.peek()
        if nxt is not None and nxt.upper() == "NOT":
            self.take()
            inner = self.unary()
            return None if inner is None else ("not", inner)
        return self.atom()

    def atom(self):
        token = self.peek()
        if token is None:
            raise ValueError("Query ends where a term was expected")
        if token == ")":
            raise ValueError("Unexpected ')' in query")
        self.take()
        if token == "(":
            node = self.expr()
            if self.peek() != ")":
                raise ValueError("Missing ')' in query")
            self.take()
            return node
        if token.upper() in _OPERATORS:
            raise ValueError(f"Operator '{token}' needs a term after it")

        fld, word = None, token
        if ":" in token:
            prefix, word = token.split(":", 1)
            if prefix.lower() not in FIELDS:
                raise ValueError(f"Unknown field '{prefix}'. Fields: {', '.join(FIELDS)}")
            fld = prefix.lower()

        stems = preprocess(word)
        if not stems:
            return None
        return ("term", fld, stems, token)


def _join(op: str, parts: list):
    parts = [p for p in parts if p is not None]
    if not parts:
        return None
    if len(parts) == 1:
        return parts[0]
    return (op, parts)


def parse_query(query: str):
    """Parse into a tree, or ``None`` for a query of only stopwords.

    Raises ``ValueError`` on malformed syntax.
    """
    return _Parser(query).parse()


def leaves(node) -> list[tuple]:
    """Every ("term", …) node in reading order."""
    if node is None:
        return []
    if node[0] == "term":
        return [node]
    if node[0] == "not":
        return leaves(node[1])
    return [leaf for child in node[1] for leaf in leaves(child)]


def describe(node) -> str:
    """The parsed tree as a fully bracketed expression, for display."""
    if node is None:
        return ""
    if node[0] == "term":
        _, fld, stems, _ = node
        label = "+".join(stems)
        return f"{fld}:{label}" if fld else label
    if node[0] == "not":
        return f"NOT {describe(node[1])}"
    joiner = f" {node[0].upper()} "
    return "(" + joiner.join(describe(c) for c in node[1]) + ")"
