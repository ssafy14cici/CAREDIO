import ast
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _record_session_status_values() -> dict[str, str]:
    path = PROJECT_ROOT / "packages" / "db" / "models" / "recording.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "RecordSessionStatusEnum":
            values = {}
            for stmt in node.body:
                if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                    values[stmt.targets[0].id] = ast.literal_eval(stmt.value)
            return values
    raise AssertionError(f"RecordSessionStatusEnum not found in {path}")


def _literal_or_status_value(node: ast.AST, status_values: dict[str, str]) -> str:
    if isinstance(node, ast.Constant):
        return ast.literal_eval(node)
    if (
        isinstance(node, ast.Attribute)
        and node.attr == "value"
        and isinstance(node.value, ast.Attribute)
        and isinstance(node.value.value, ast.Name)
        and node.value.value.id == "RecordSessionStatusEnum"
    ):
        return status_values[node.value.attr]
    raise AssertionError(f"unsupported set value: {ast.dump(node)}")


def _literal_set_from_assign(path: Path, name: str) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    status_values = _record_session_status_values()
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
            if not isinstance(node.value, ast.Set):
                raise AssertionError(f"{name} is not a set literal in {path}")
            return {_literal_or_status_value(elt, status_values) for elt in node.value.elts}
    raise AssertionError(f"{name} not found in {path}")


# S3 재시도가 TIMEOUT 상태를 대상으로 하지 않는 테스트
def test_s3_retry_does_not_target_live_timeout_statuses():
    retry_statuses = _literal_set_from_assign(PROJECT_ROOT / "worker" / "tasks" / "retry_s3_migration.py", "MIGRATION_RECOVERY_STATUSES")
    stuck_statuses = _literal_set_from_assign(PROJECT_ROOT / "worker" / "tasks" / "auto_recovery.py", "STUCK_STATUSES")

    assert "TIMEOUT" not in retry_statuses
    assert "TIMEOUT_PROCESSING" not in retry_statuses
    assert "TIMEOUT" not in stuck_statuses
    assert "TIMEOUT_PROCESSING" not in stuck_statuses
