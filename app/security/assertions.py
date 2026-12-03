"""What the agent may change in the repository's own tests: how they use the dependency, never what they check."""
import ast

# Methods the dependency renamed without changing their meaning.
RENAMED = {"pydantic": {
    "__root__": "root", "dict": "model_dump", "json": "model_dump_json", "parse_obj": "model_validate",
    "parse_raw": "model_validate_json", "construct": "model_construct", "copy": "model_copy",
    "schema": "model_json_schema", "update_forward_refs": "model_rebuild", "__fields__": "model_fields",
    "__fields_set__": "model_fields_set",
}, "numpy": {
    "trapz": "trapezoid", "row_stack": "vstack", "product": "prod", "cumproduct": "cumprod", "alltrue": "all", "sometrue": "any",
    "float_": "float64", "complex_": "complex128", "NaN": "nan", "Inf": "inf", "infty": "inf", "round_": "round",
}}


def _is_test_class(node: ast.ClassDef) -> bool:
    return node.name.startswith("Test") or any(isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name.startswith("test")
                                               for n in node.body)


def _is_data(node: ast.stmt) -> bool:
    if isinstance(node, ast.Assign):
        return all(isinstance(t, ast.Name) for t in node.targets)
    if isinstance(node, ast.Expr):
        return isinstance(node.value, ast.Constant)
    return isinstance(node, ast.AnnAssign | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Pass)


def _special_names(node: ast.ClassDef) -> set[str]:
    names = {n.name for n in ast.walk(node) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)}
    names |= {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    return {n for n in names if n.startswith("__") and n.endswith("__")}


class _Essence(ast.NodeTransformer):
    """Removes what may change (imports, data classes, renamed methods), so that the rest can be compared."""

    def __init__(self, renamed: dict[str, str]):
        self.renamed, self.imports, self.classes = renamed, set(), []

    def visit_Import(self, node: ast.Import) -> None:
        self.imports |= {(a.name, "", a.asname) for a in node.names}

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        self.imports |= {("." * node.level + (node.module or ""), a.name, a.asname) for a in node.names}

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        node.attr = self.renamed.get(node.attr, node.attr)
        return self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        if _is_test_class(node):
            return self.generic_visit(node)
        self.classes.append(node)
        return ast.Expr(ast.Constant(f"class {node.name}"))


def unsafe_test_change(old: str, new: str, dependency: str) -> str | None:
    """Why this change to a test file is not allowed, or None."""
    before, after = (_Essence(RENAMED.get(dependency, {})) for _ in range(2))
    if ast.dump(before.visit(ast.parse(old))) != ast.dump(after.visit(ast.parse(new))):
        return "only data classes, imports and renamed methods may change in tests"
    for module, name, alias in after.imports - before.imports:
        if module.split(".")[0] not in (dependency, "typing", "typing_extensions") or alias or name in ("", "*"):
            return f"tests may not add the import {module} {name}".rstrip()
    for a, b in zip(before.classes, after.classes):
        if not all(map(_is_data, b.body)):
            return f"class {b.name} in tests may only contain fields and methods"
        if list(map(ast.dump, a.decorator_list)) != list(map(ast.dump, b.decorator_list)):
            return f"decorators of class {b.name} in tests may not change"
        if new_names := _special_names(b) - _special_names(a):
            return f"class {b.name} in tests may not add {sorted(new_names)}"
    return None
