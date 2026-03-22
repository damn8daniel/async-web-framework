"""
Lightweight template engine with Jinja-like syntax.

Supports:
- Variable interpolation: {{ variable }}
- For loops: {% for item in items %} ... {% endfor %}
- Conditionals: {% if cond %} ... {% elif cond %} ... {% else %} ... {% endif %}
- Dot notation: {{ user.name }}
- Filters: {{ name|upper }}, {{ name|lower }}, {{ name|title }}
- Template inheritance: {% extends "base.html" %} / {% block name %} ... {% endblock %}
- Includes: {% include "partial.html" %}
"""

from __future__ import annotations

import html
import os
import re
from pathlib import Path
from typing import Any


class TemplateError(Exception):
    """Raised on template syntax or rendering errors."""


# Token types
_VAR_RE = re.compile(r"\{\{(.+?)\}\}")
_TAG_RE = re.compile(r"\{%(.+?)%\}")
_COMMENT_RE = re.compile(r"\{#.+?#\}", re.DOTALL)


class _Node:
    """Base AST node."""
    def render(self, context: dict[str, Any]) -> str:
        raise NotImplementedError


class _TextNode(_Node):
    __slots__ = ("text",)

    def __init__(self, text: str) -> None:
        self.text = text

    def render(self, context: dict[str, Any]) -> str:
        return self.text


class _VarNode(_Node):
    __slots__ = ("expression", "filters")

    def __init__(self, expression: str, filters: list[str]) -> None:
        self.expression = expression
        self.filters = filters

    def render(self, context: dict[str, Any]) -> str:
        value = _resolve(self.expression, context)
        for f in self.filters:
            value = _apply_filter(f, value)
        return str(value) if value is not None else ""


class _ForNode(_Node):
    __slots__ = ("var_name", "iterable_expr", "body", "else_body")

    def __init__(
        self,
        var_name: str,
        iterable_expr: str,
        body: list[_Node],
        else_body: list[_Node],
    ) -> None:
        self.var_name = var_name
        self.iterable_expr = iterable_expr
        self.body = body
        self.else_body = else_body

    def render(self, context: dict[str, Any]) -> str:
        iterable = _resolve(self.iterable_expr, context)
        if not iterable:
            return "".join(n.render(context) for n in self.else_body)

        parts: list[str] = []
        items = list(iterable)
        for i, item in enumerate(items):
            child_ctx = {
                **context,
                self.var_name: item,
                "loop": {
                    "index": i + 1,
                    "index0": i,
                    "first": i == 0,
                    "last": i == len(items) - 1,
                    "length": len(items),
                },
            }
            parts.append("".join(n.render(child_ctx) for n in self.body))
        return "".join(parts)


class _IfNode(_Node):
    __slots__ = ("branches",)

    def __init__(
        self, branches: list[tuple[str | None, list[_Node]]]
    ) -> None:
        # Each branch is (condition_expr | None for else, body_nodes)
        self.branches = branches

    def render(self, context: dict[str, Any]) -> str:
        for condition, body in self.branches:
            if condition is None or _eval_condition(condition, context):
                return "".join(n.render(context) for n in body)
        return ""


class _BlockNode(_Node):
    __slots__ = ("name", "body")

    def __init__(self, name: str, body: list[_Node]) -> None:
        self.name = name
        self.body = body

    def render(self, context: dict[str, Any]) -> str:
        # Check if this block has been overridden
        blocks = context.get("_blocks", {})
        if self.name in blocks:
            return "".join(n.render(context) for n in blocks[self.name])
        return "".join(n.render(context) for n in self.body)


class _IncludeNode(_Node):
    __slots__ = ("template_name", "engine")

    def __init__(self, template_name: str, engine: TemplateEngine) -> None:
        self.template_name = template_name
        self.engine = engine

    def render(self, context: dict[str, Any]) -> str:
        return self.engine.render(self.template_name, **context)


def _resolve(expr: str, context: dict[str, Any]) -> Any:
    """Resolve a dotted expression like 'user.name' against a context dict."""
    parts = expr.strip().split(".")
    value: Any = context
    for part in parts:
        if isinstance(value, dict):
            value = value.get(part)
        else:
            value = getattr(value, part, None)
        if value is None:
            return None
    return value


BUILTIN_FILTERS: dict[str, Any] = {
    "upper": lambda v: str(v).upper(),
    "lower": lambda v: str(v).lower(),
    "title": lambda v: str(v).title(),
    "strip": lambda v: str(v).strip(),
    "escape": lambda v: html.escape(str(v)),
    "length": lambda v: len(v) if v else 0,
    "default": lambda v, d="": v if v else d,
    "join": lambda v, sep=", ": sep.join(str(i) for i in v) if v else "",
}


def _apply_filter(name: str, value: Any) -> Any:
    fn = BUILTIN_FILTERS.get(name)
    if fn is None:
        raise TemplateError(f"Unknown filter: {name!r}")
    return fn(value)


def _eval_condition(expr: str, context: dict[str, Any]) -> bool:
    """
    Evaluate a simple condition expression.
    Supports: truthiness, 'not', '==', '!=', 'and', 'or', 'in'.
    """
    expr = expr.strip()

    # Handle 'not' prefix
    if expr.startswith("not "):
        return not _eval_condition(expr[4:], context)

    # Handle 'and'
    if " and " in expr:
        parts = expr.split(" and ", 1)
        return _eval_condition(parts[0], context) and _eval_condition(
            parts[1], context
        )

    # Handle 'or'
    if " or " in expr:
        parts = expr.split(" or ", 1)
        return _eval_condition(parts[0], context) or _eval_condition(
            parts[1], context
        )

    # Handle 'in'
    if " in " in expr:
        left, _, right = expr.partition(" in ")
        left_val = _resolve_or_literal(left.strip(), context)
        right_val = _resolve_or_literal(right.strip(), context)
        return left_val in right_val if right_val else False

    # Handle comparisons
    for op in ("==", "!=", ">=", "<=", ">", "<"):
        if op in expr:
            left, _, right = expr.partition(op)
            left_val = _resolve_or_literal(left.strip(), context)
            right_val = _resolve_or_literal(right.strip(), context)
            if op == "==":
                return left_val == right_val
            elif op == "!=":
                return left_val != right_val
            elif op == ">=":
                return left_val >= right_val
            elif op == "<=":
                return left_val <= right_val
            elif op == ">":
                return left_val > right_val
            elif op == "<":
                return left_val < right_val

    # Simple truthiness
    return bool(_resolve(expr, context))


def _resolve_or_literal(expr: str, context: dict[str, Any]) -> Any:
    """Resolve an expression, handling string/number literals."""
    if (expr.startswith('"') and expr.endswith('"')) or (
        expr.startswith("'") and expr.endswith("'")
    ):
        return expr[1:-1]
    if expr == "True":
        return True
    if expr == "False":
        return False
    if expr == "None":
        return None
    try:
        return int(expr)
    except ValueError:
        pass
    try:
        return float(expr)
    except ValueError:
        pass
    return _resolve(expr, context)


class _Parser:
    """Tokenize and parse template source into an AST."""

    def __init__(self, source: str, engine: TemplateEngine | None = None) -> None:
        self.source = _COMMENT_RE.sub("", source)
        self.engine = engine
        self.pos = 0
        self.tokens = self._tokenize()
        self.idx = 0

    def _tokenize(self) -> list[tuple[str, str]]:
        """Split source into (type, content) tokens."""
        tokens: list[tuple[str, str]] = []
        combined = re.compile(r"(\{\{.+?\}\}|\{%.+?%\})", re.DOTALL)
        parts = combined.split(self.source)

        for part in parts:
            if not part:
                continue
            if part.startswith("{{") and part.endswith("}}"):
                tokens.append(("var", part[2:-2].strip()))
            elif part.startswith("{%") and part.endswith("%}"):
                tokens.append(("tag", part[2:-2].strip()))
            else:
                tokens.append(("text", part))

        return tokens

    def parse(self) -> list[_Node]:
        return self._parse_nodes()

    def _parse_nodes(
        self, stop_tags: set[str] | None = None
    ) -> list[_Node]:
        nodes: list[_Node] = []
        stop_tags = stop_tags or set()

        while self.idx < len(self.tokens):
            tok_type, content = self.tokens[self.idx]

            if tok_type == "tag":
                tag_name = content.split()[0] if content.split() else content
                if tag_name in stop_tags:
                    break

            if tok_type == "text":
                nodes.append(_TextNode(content))
                self.idx += 1
            elif tok_type == "var":
                parts = content.split("|")
                expr = parts[0].strip()
                filters = [f.strip() for f in parts[1:]]
                nodes.append(_VarNode(expr, filters))
                self.idx += 1
            elif tok_type == "tag":
                nodes.append(self._parse_tag(content))
            else:
                self.idx += 1

        return nodes

    def _parse_tag(self, content: str) -> _Node:
        parts = content.split(None, 1)
        tag_name = parts[0]
        tag_body = parts[1] if len(parts) > 1 else ""

        if tag_name == "for":
            return self._parse_for(tag_body)
        elif tag_name == "if":
            return self._parse_if(tag_body)
        elif tag_name == "block":
            return self._parse_block(tag_body)
        elif tag_name == "include":
            return self._parse_include(tag_body)
        elif tag_name == "extends":
            # Handled at a higher level
            self.idx += 1
            return _TextNode("")
        else:
            raise TemplateError(f"Unknown tag: {tag_name!r}")

    def _parse_for(self, tag_body: str) -> _ForNode:
        match = re.match(r"(\w+)\s+in\s+(.+)", tag_body)
        if not match:
            raise TemplateError(f"Invalid for syntax: {tag_body!r}")

        var_name = match.group(1)
        iterable_expr = match.group(2).strip()

        self.idx += 1  # consume 'for' tag
        body = self._parse_nodes({"endfor", "else"})

        else_body: list[_Node] = []
        if self.idx < len(self.tokens):
            _, content = self.tokens[self.idx]
            if content.strip() == "else":
                self.idx += 1
                else_body = self._parse_nodes({"endfor"})

        self.idx += 1  # consume 'endfor'
        return _ForNode(var_name, iterable_expr, body, else_body)

    def _parse_if(self, condition: str) -> _IfNode:
        self.idx += 1  # consume 'if' tag
        branches: list[tuple[str | None, list[_Node]]] = []

        body = self._parse_nodes({"endif", "elif", "else"})
        branches.append((condition, body))

        while self.idx < len(self.tokens):
            _, content = self.tokens[self.idx]
            tag = content.strip()

            if tag == "endif":
                self.idx += 1
                break
            elif tag.startswith("elif "):
                elif_cond = tag[5:].strip()
                self.idx += 1
                elif_body = self._parse_nodes({"endif", "elif", "else"})
                branches.append((elif_cond, elif_body))
            elif tag == "else":
                self.idx += 1
                else_body = self._parse_nodes({"endif"})
                branches.append((None, else_body))
                if self.idx < len(self.tokens):
                    self.idx += 1  # consume 'endif'
                break

        return _IfNode(branches)

    def _parse_block(self, name: str) -> _BlockNode:
        name = name.strip()
        self.idx += 1
        body = self._parse_nodes({"endblock"})
        self.idx += 1  # consume 'endblock'
        return _BlockNode(name, body)

    def _parse_include(self, tag_body: str) -> _IncludeNode:
        # Strip quotes
        name = tag_body.strip().strip("\"'")
        self.idx += 1
        if self.engine is None:
            raise TemplateError("Cannot use {% include %} without a TemplateEngine")
        return _IncludeNode(name, self.engine)


class TemplateEngine:
    """
    Template engine that loads templates from a directory.

    Usage:
        engine = TemplateEngine("/path/to/templates")
        output = engine.render("index.html", title="Hello", items=[1,2,3])
    """

    __slots__ = ("_template_dir", "_cache")

    def __init__(self, template_dir: str | Path) -> None:
        self._template_dir = Path(template_dir)
        self._cache: dict[str, list[_Node]] = {}

    def render(self, template_name: str, **context: Any) -> str:
        """Render a template with the given context variables."""
        source = self._load(template_name)

        # Check for {% extends "base.html" %}
        extends_match = re.match(
            r'\s*\{%\s*extends\s+["\'](.+?)["\']\s*%\}', source
        )
        if extends_match:
            parent_name = extends_match.group(1)
            # Parse child to extract blocks
            child_nodes = self._parse(source, template_name)
            child_blocks: dict[str, list[_Node]] = {}
            self._extract_blocks(child_nodes, child_blocks)
            context["_blocks"] = child_blocks
            return self.render(parent_name, **context)

        nodes = self._parse(source, template_name)
        return "".join(node.render(context) for node in nodes)

    def render_string(self, source: str, **context: Any) -> str:
        """Render a template from a raw string."""
        parser = _Parser(source, engine=self)
        nodes = parser.parse()
        return "".join(node.render(context) for node in nodes)

    def _load(self, name: str) -> str:
        path = self._template_dir / name
        if not path.is_file():
            raise TemplateError(f"Template not found: {name}")
        return path.read_text(encoding="utf-8")

    def _parse(self, source: str, name: str) -> list[_Node]:
        if name not in self._cache:
            parser = _Parser(source, engine=self)
            self._cache[name] = parser.parse()
        return self._cache[name]

    def _extract_blocks(
        self, nodes: list[_Node], blocks: dict[str, list[_Node]]
    ) -> None:
        for node in nodes:
            if isinstance(node, _BlockNode):
                blocks[node.name] = node.body
