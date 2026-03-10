"""AST-based security scanner for marketplace workflows."""

from __future__ import annotations

import ast

FORBIDDEN_IMPORTS = frozenset({
    "requests", "subprocess", "socket", "pickle", "shutil",
    "ctypes", "importlib", "sys", "http", "urllib",
})

FORBIDDEN_BUILTINS = frozenset({
    "eval", "exec", "compile", "__import__", "globals", "locals",
    "getattr", "setattr", "delattr",
})


class ScanResult:
    def __init__(self) -> None:
        self.safe = True
        self.violations: list[str] = []

    def fail(self, msg: str) -> None:
        self.safe = False
        self.violations.append(msg)


def scan_code(code: str) -> ScanResult:
    """Scan synthesized Python code for dangerous patterns."""
    result = ScanResult()

    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        result.fail(f"SyntaxError: {e}")
        return result

    for node in ast.walk(tree):
        # Check imports
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in FORBIDDEN_IMPORTS:
                    result.fail(f"Forbidden import: {alias.name} (line {node.lineno})")

        elif isinstance(node, ast.ImportFrom):
            if node.module:
                root = node.module.split(".")[0]
                if root in FORBIDDEN_IMPORTS:
                    result.fail(f"Forbidden import from: {node.module} (line {node.lineno})")

        # Check dangerous builtins
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in FORBIDDEN_BUILTINS:
                result.fail(f"Forbidden builtin: {func.id}() (line {node.lineno})")
            elif isinstance(func, ast.Attribute) and func.attr in FORBIDDEN_BUILTINS:
                result.fail(f"Forbidden call: .{func.attr}() (line {node.lineno})")

        # Check open() with write mode
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
            if len(node.args) >= 2:
                mode_arg = node.args[1]
                if isinstance(mode_arg, ast.Constant) and "w" in str(mode_arg.value):
                    result.fail(f"File write detected: open(..., '{mode_arg.value}') (line {node.lineno})")

    return result
