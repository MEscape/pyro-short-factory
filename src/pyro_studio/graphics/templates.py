"""Declarative components: a graphic described as data, so an agent can create one safely.

A template is a JSON file with parameters, an HTML snippet and GSAP lines. There is no code
execution: the HTML may not contain scripts, links or event handlers, and every JS line must be a
plain `tl.` or `gsap.set(` call on the shared timeline. Numeric expressions are evaluated by a tiny
arithmetic interpreter. Anything else is rejected at load time with a message the agent can read.

Placeholders: `[[name]]` inserts a parameter (HTML-escaped), `[[=expr]]` inserts a number computed
from the numeric parameters, `[[node]]` the element id, `[[start]]`, `[[end]]` and `[[dur]]` the cue
times in seconds, `[[attrs]]` the id, class and timing attributes the renderer needs.
"""

import ast
import html
import json
import operator
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, create_model

from pyro_studio.creative.plan import Cue
from pyro_studio.graphics.components import CATALOG, LIBRARY_RENDERERS, Ctx, Fragment

NAME = re.compile(r"^[a-z][a-z0-9_]{2,31}$")
PLACEHOLDER = re.compile(r"\[\[(=?)\s*([^\]]+?)\s*\]\]")
FORBIDDEN_HTML = re.compile(
    r"<\s*(script|iframe|object|embed|link|meta|style|base)|javascript:|on[a-z]+\s*=|https?:|//|url\s*\(",
    re.I,
)
FORBIDDEN_JS = re.compile(
    r"fetch|import|eval|window|document|XMLHttp|Function|constructor|localStorage|cookie|setTimeout|setInterval|require|\bthis\b|=>",
    re.I,
)
MAX_BYTES = 6000
OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
    ast.Mod: operator.mod,
}
FUNCTIONS = {"min": min, "max": max, "round": round, "abs": abs}


class TemplateError(ValueError):
    """The template is invalid; the message says what to change."""


class ParamSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str = Field(pattern="^(string|number|color)$")
    default: str | float
    min: float | None = None
    max: float | None = None


class TemplateSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    description: str = Field(min_length=10, max_length=200)
    params: dict[str, ParamSpec]
    html: str
    js: list[str]


def _evaluate(expression: str, names: dict[str, float]) -> float:
    def walk(node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in names:
            return names[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            return float(OPERATORS[type(node.op)](walk(node.left), walk(node.right)))
        if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
            return float(OPERATORS[type(node.op)](walk(node.operand)))
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in FUNCTIONS
            and not node.keywords
        ):
            return float(FUNCTIONS[node.func.id](*[walk(a) for a in node.args]))
        raise TemplateError(
            f"expression {expression!r} uses something other than numbers, parameters and + - * / %"
        )

    try:
        return walk(ast.parse(expression, mode="eval").body)
    except (SyntaxError, ZeroDivisionError) as error:
        raise TemplateError(f"expression {expression!r} is invalid: {error}") from error


def validate(spec: TemplateSpec) -> None:
    if not NAME.match(spec.name):
        raise TemplateError("name must be lower case letters, digits and '_', 3 to 32 characters")
    if spec.name in CATALOG:
        raise TemplateError(f"{spec.name!r} is a built-in component; choose another name")
    if len(json.dumps(spec.model_dump())) > MAX_BYTES:
        raise TemplateError(f"template is larger than {MAX_BYTES} bytes")
    if FORBIDDEN_HTML.search(spec.html):
        raise TemplateError("html may not contain scripts, links, event handlers, urls or '//'")
    if "[[attrs]]" not in spec.html:
        raise TemplateError("the outer html element needs [[attrs]] so the renderer can time it")
    if not spec.js:
        raise TemplateError("add at least one animation line")
    for line in spec.js:
        if not (
            line.startswith("tl.") or line.startswith("gsap.set(")
        ) or not line.rstrip().endswith(";"):
            raise TemplateError(
                f"js line must be one tl. or gsap.set( call ending in ';': {line[:60]!r}"
            )
        if FORBIDDEN_JS.search(line):
            raise TemplateError(f"js line uses something that is not allowed: {line[:60]!r}")
    known = {*spec.params, "node", "start", "end", "dur", "attrs"}
    numbers = {k for k, p in spec.params.items() if p.type == "number"}
    for text in (spec.html, *spec.js):
        for is_expr, body in PLACEHOLDER.findall(text):
            if is_expr:
                _evaluate(
                    body, dict.fromkeys(numbers, 1.0) | {"start": 0.0, "end": 1.0, "dur": 1.0}
                )
            elif body not in known:
                raise TemplateError(f"unknown placeholder [[{body}]]; known: {sorted(known)}")
    for key, param in spec.params.items():
        if param.type == "number" and not isinstance(param.default, int | float):
            raise TemplateError(f"parameter {key}: a number needs a numeric default")
        if param.type == "color" and not re.fullmatch(r"#[0-9a-fA-F]{6}", str(param.default)):
            raise TemplateError(f"parameter {key}: a colour looks like #ff5a1f")


def _params_model(spec: TemplateSpec) -> type[BaseModel]:
    fields: dict[str, Any] = {}
    for key, p in spec.params.items():
        if p.type == "number":
            fields[key] = (float, Field(default=float(p.default), ge=p.min, le=p.max))
        elif p.type == "color":
            fields[key] = (str, Field(default=str(p.default), pattern="^#[0-9a-fA-F]{6}$"))
        else:
            fields[key] = (str, Field(default=str(p.default), max_length=80))
    return create_model(
        f"{spec.name}_params", __config__=ConfigDict(extra="forbid", frozen=True), **fields
    )


def render_template(spec: TemplateSpec, cue: Cue, values: BaseModel) -> Fragment:
    params = values.model_dump()
    numbers = {k: float(v) for k, v in params.items() if spec.params[k].type == "number"}
    specials = {
        "node": cue.id,
        "start": f"{cue.start_s:.3f}",
        "end": f"{cue.end_s:.3f}",
        "dur": f"{cue.end_s - cue.start_s:.3f}",
        "attrs": f'id="{cue.id}" class="clip" data-start="{cue.start_s:.3f}" data-duration="{cue.end_s - cue.start_s:.3f}"',
    }
    env = numbers | {"start": cue.start_s, "end": cue.end_s, "dur": cue.end_s - cue.start_s}

    def fill(text: str) -> str:
        def replace(match: re.Match[str]) -> str:
            is_expr, body = match.groups()
            if is_expr:
                return f"{_evaluate(body, env):.3f}"
            if body in specials:
                return str(specials[body])
            return html.escape(str(params[body]))

        return PLACEHOLDER.sub(replace, text)

    return Fragment(fill(spec.html), "\n".join(fill(line) for line in spec.js))


class TemplateComponent:
    def __init__(self, spec: TemplateSpec) -> None:
        validate(spec)
        self.spec = spec
        self.params = _params_model(spec)

    def render(self, cue: Cue, ctx: Ctx) -> Fragment:
        try:
            values = self.params.model_validate(cue.params)
        except ValidationError as error:
            raise TemplateError(
                f"{self.spec.name}: bad parameters: {error.errors()[0]['msg']}"
            ) from error
        return render_template(self.spec, cue, values)


LIBRARY: dict[str, TemplateComponent] = {}


def load_template(path: Path) -> TemplateComponent:
    try:
        spec = TemplateSpec.model_validate_json(path.read_text(encoding="utf-8"))
    except (ValidationError, OSError, ValueError) as error:
        raise TemplateError(f"{path.name}: {str(error)[:300]}") from error
    return TemplateComponent(spec)


def register_library(folder: Path) -> list[str]:
    """Load every `*.json` template in `folder`; a bad file raises, so nothing half-loads."""
    loaded = {}
    for path in sorted(folder.glob("*.json")):
        component = load_template(path)
        loaded[component.spec.name] = component
    LIBRARY.update(loaded)
    for name, component in loaded.items():
        LIBRARY_RENDERERS[name] = component.render
    return sorted(loaded)
