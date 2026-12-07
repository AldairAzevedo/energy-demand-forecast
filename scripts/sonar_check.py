"""Verificador estático complementar alinhado às regras SonarQube (S1192, S5713 e S6983)."""

import ast
import json
import os
import re
import sys
from collections import defaultdict
from typing import Dict, List, Set, Tuple, Type

_MIN_LITERAL_LEN = 5
_MIN_REPEAT_COUNT = 3
_WORD_RE = re.compile(r"\w+")

_EXCEPTION_REGISTRY: Dict[str, Type[BaseException]] = {
    "BaseException": BaseException,
    "Exception": Exception,
    "OSError": OSError,
    "IOError": IOError,
    "FileNotFoundError": FileNotFoundError,
    "PermissionError": PermissionError,
    "ValueError": ValueError,
    "TypeError": TypeError,
    "KeyError": KeyError,
    "IndexError": IndexError,
    "RuntimeError": RuntimeError,
    "ImportError": ImportError,
    "ModuleNotFoundError": ModuleNotFoundError,
    "json.JSONDecodeError": json.JSONDecodeError,
    "JSONDecodeError": json.JSONDecodeError,
}


def _collect_dir_py_files(directory: str) -> List[str]:
    found: List[str] = []
    for root, _dirs, names in os.walk(directory):
        if "__pycache__" in root:
            continue
        for name in sorted(names):
            if name.endswith(".py"):
                found.append(os.path.join(root, name))
    return found


def _iter_python_files(targets: List[str]) -> List[str]:
    files: List[str] = []
    for target in targets:
        if os.path.isfile(target) and target.endswith(".py"):
            files.append(target)
        elif os.path.isdir(target):
            files.extend(_collect_dir_py_files(target))
    return sorted(files)


def _ignored_constant_ids(tree: ast.AST) -> Set[int]:
    ids: Set[int] = set()
    func_types = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            for part in node.values:
                if isinstance(part, ast.Constant):
                    ids.add(id(part))
            continue
        if not isinstance(node, func_types) or not node.body:
            continue
        first_stmt = node.body[0]
        if isinstance(first_stmt, ast.Expr) and isinstance(first_stmt.value, ast.Constant):
            if isinstance(first_stmt.value.value, str):
                ids.add(id(first_stmt.value))
    return ids


def _is_s1192_candidate(node: ast.AST, doc_ids: Set[int]) -> bool:
    if id(node) in doc_ids or not isinstance(node, ast.Constant):
        return False
    val = node.value
    if not isinstance(val, str) or len(val) < _MIN_LITERAL_LEN or val.isspace():
        return False
    return _WORD_RE.fullmatch(val) is None


def _check_s1192_literals(path: str, tree: ast.AST) -> List[str]:
    doc_ids = _ignored_constant_ids(tree)
    occurrences: Dict[str, List[int]] = defaultdict(list)

    for node in ast.walk(tree):
        if _is_s1192_candidate(node, doc_ids):
            assert isinstance(node, ast.Constant)
            occurrences[str(node.value)].append(getattr(node, "lineno", 1))

    issues: List[str] = []
    for literal, lines in occurrences.items():
        if len(lines) >= _MIN_REPEAT_COUNT:
            preview = literal[:45] + ("..." if len(literal) > 45 else "")
            issues.append(
                f"{path}:{lines[0]}: [python:S1192] Literal {preview!r} repetido "
                f"{len(lines)}x (extraia para constante)."
            )
    return issues


def _resolve_exc_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return f"{node.value.id}.{node.attr}"
    return ""


def _find_redundant_in_tuple(
    elts: List[ast.expr], fallback_line: int
) -> List[Tuple[str, str, int]]:
    resolved: List[Tuple[str, Type[BaseException], int]] = []
    for elt in elts:
        name = _resolve_exc_name(elt)
        exc_cls = _EXCEPTION_REGISTRY.get(name)
        if exc_cls is not None:
            resolved.append((name, exc_cls, getattr(elt, "lineno", fallback_line)))

    found: List[Tuple[str, str, int]] = []
    for idx_a, (name_a, cls_a, line_a) in enumerate(resolved):
        parent = next(
            (
                name_b
                for idx_b, (name_b, cls_b, _) in enumerate(resolved)
                if idx_a != idx_b and issubclass(cls_a, cls_b)
            ),
            None,
        )
        if parent is not None:
            found.append((name_a, parent, line_a))
    return found


def _check_s5713_exceptions(path: str, tree: ast.AST) -> List[str]:
    issues: List[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler) or not isinstance(node.type, ast.Tuple):
            continue
        for name_a, name_b, line_a in _find_redundant_in_tuple(node.type.elts, node.lineno):
            issues.append(
                f"{path}:{line_a}: [python:S5713] Exceção redundante {name_a!r} "
                f"(já herdada por {name_b!r})."
            )
    return issues


def _check_s6983_dataloader(path: str, tree: ast.AST) -> List[str]:
    issues: List[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func_name = _resolve_exc_name(node.func)
        if func_name not in ("DataLoader", "torch.utils.data.DataLoader"):
            continue
        has_workers = any(kw.arg == "num_workers" for kw in node.keywords)
        if not has_workers:
            issues.append(
                f"{path}:{node.lineno}: [python:S6983] Especifique `num_workers` no DataLoader."
            )
    return issues


def _check_s7498_dict_calls(path: str, tree: ast.AST) -> List[str]:
    issues: List[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _resolve_exc_name(node.func) == "dict":
            if node.keywords and not node.args and all(kw.arg is not None for kw in node.keywords):
                issues.append(
                    f"{path}:{node.lineno}: [python:S7498] Use literal {{...}} em vez de dict(...)."
                )
    return issues


def _check_s3358_nested_ternary(path: str, tree: ast.AST) -> List[str]:
    issues: List[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.IfExp):
            continue
        if isinstance(node.body, ast.IfExp) or isinstance(node.orelse, ast.IfExp):
            issues.append(
                f"{path}:{node.lineno}: [python:S3358] Extraia expressão condicional aninhada."
            )
    return issues


def check_paths(targets: List[str]) -> List[str]:
    """Executa verificações S1192, S5713, S6983, S7498 e S3358 nos alvos Python."""
    all_issues: List[str] = []
    for path in _iter_python_files(targets):
        with open(path, "r", encoding="utf-8") as handle:
            source = handle.read()
        tree = ast.parse(source, filename=path)
        all_issues.extend(_check_s1192_literals(path, tree))
        all_issues.extend(_check_s5713_exceptions(path, tree))
        all_issues.extend(_check_s6983_dataloader(path, tree))
        all_issues.extend(_check_s7498_dict_calls(path, tree))
        all_issues.extend(_check_s3358_nested_ternary(path, tree))
    return all_issues


def main() -> None:
    targets = sys.argv[1:] or ["src", "presentation", "scripts", "streamlit_app.py"]
    issues = check_paths(targets)
    if issues:
        for item in issues:
            print(item)
        sys.exit(1)
    print("Sonar Check (S1192 / S5713 / S6983): 0 warnings encontrados.")
    sys.exit(0)


if __name__ == "__main__":
    main()
