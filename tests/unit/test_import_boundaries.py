import ast
from pathlib import Path

FORBIDDEN_IMPORTS = {
    "langchain",
    "langchain_core",
    "langgraph",
    "pydantic_ai",
    "fastapi",
    "httpx",
    "openai",
    "anthropic",
    "groq",
}


def test_engine_has_zero_forbidden_imports() -> None:
    engine_dir = Path(__file__).resolve().parents[2] / "engine"
    py_files = sorted(engine_dir.rglob("*.py"))
    assert py_files, "Expected Python modules in engine/"

    violations: list[str] = []
    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top in FORBIDDEN_IMPORTS:
                        violations.append(f"{path.name}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                if top in FORBIDDEN_IMPORTS:
                    violations.append(f"{path.name}: from {node.module} import ...")

    assert violations == [], f"Forbidden imports in engine/: {violations}"
