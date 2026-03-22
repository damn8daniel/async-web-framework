"""Tests for the template engine."""

import os
import tempfile
import pytest
from zephyr.template.engine import TemplateEngine, TemplateError


class TestTemplateEngine:
    def test_variable_interpolation(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        result = engine.render_string("Hello, {{ name }}!", name="World")
        assert result == "Hello, World!"

    def test_dot_notation(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        result = engine.render_string(
            "{{ user.name }}",
            user={"name": "Alice"},
        )
        assert result == "Alice"

    def test_for_loop(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        result = engine.render_string(
            "{% for item in items %}{{ item }} {% endfor %}",
            items=["a", "b", "c"],
        )
        assert result == "a b c "

    def test_for_loop_with_index(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        result = engine.render_string(
            "{% for item in items %}{{ loop.index }}:{{ item }} {% endfor %}",
            items=["x", "y"],
        )
        assert result == "1:x 2:y "

    def test_for_empty_with_else(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        result = engine.render_string(
            "{% for item in items %}{{ item }}{% else %}empty{% endfor %}",
            items=[],
        )
        assert result == "empty"

    def test_if_true(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        result = engine.render_string(
            "{% if show %}visible{% endif %}",
            show=True,
        )
        assert result == "visible"

    def test_if_false(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        result = engine.render_string(
            "{% if show %}visible{% endif %}",
            show=False,
        )
        assert result == ""

    def test_if_elif_else(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        template = (
            "{% if status == 'active' %}Active"
            "{% elif status == 'pending' %}Pending"
            "{% else %}Unknown{% endif %}"
        )
        assert engine.render_string(template, status="active") == "Active"
        assert engine.render_string(template, status="pending") == "Pending"
        assert engine.render_string(template, status="other") == "Unknown"

    def test_filter_upper(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        result = engine.render_string("{{ name|upper }}", name="hello")
        assert result == "HELLO"

    def test_filter_lower(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        result = engine.render_string("{{ name|lower }}", name="HELLO")
        assert result == "hello"

    def test_filter_title(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        result = engine.render_string("{{ name|title }}", name="hello world")
        assert result == "Hello World"

    def test_unknown_filter(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        with pytest.raises(TemplateError, match="Unknown filter"):
            engine.render_string("{{ name|nonexistent }}", name="test")

    def test_nested_structures(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        template = "{% for user in users %}{{ user.name }}: {{ user.role }} {% endfor %}"
        result = engine.render_string(
            template,
            users=[
                {"name": "Alice", "role": "admin"},
                {"name": "Bob", "role": "user"},
            ],
        )
        assert result == "Alice: admin Bob: user "

    def test_condition_with_not(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        result = engine.render_string(
            "{% if not hidden %}shown{% endif %}",
            hidden=False,
        )
        assert result == "shown"

    def test_condition_with_comparison(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        result = engine.render_string(
            "{% if count > 0 %}has items{% endif %}",
            count=5,
        )
        assert result == "has items"

    def test_file_template(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            template_path = os.path.join(tmpdir, "test.html")
            with open(template_path, "w") as f:
                f.write("<h1>{{ title }}</h1>")

            engine = TemplateEngine(tmpdir)
            result = engine.render("test.html", title="Hello")
            assert result == "<h1>Hello</h1>"

    def test_template_not_found(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        with pytest.raises(TemplateError, match="Template not found"):
            engine.render("nonexistent.html")

    def test_include(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, "header.html"), "w") as f:
                f.write("<header>{{ title }}</header>")
            with open(os.path.join(tmpdir, "page.html"), "w") as f:
                f.write("{% include 'header.html' %}<main>content</main>")

            engine = TemplateEngine(tmpdir)
            result = engine.render("page.html", title="Test")
            assert result == "<header>Test</header><main>content</main>"

    def test_comments_stripped(self) -> None:
        engine = TemplateEngine(tempfile.gettempdir())
        result = engine.render_string(
            "before{# this is a comment #}after"
        )
        assert result == "beforeafter"
