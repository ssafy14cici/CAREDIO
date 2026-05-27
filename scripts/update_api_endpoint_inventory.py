import json
from collections import OrderedDict
from pathlib import Path

OPENAPI_PATH = Path("docs/API_OpenAPI.json")
OUT_PATH = Path("docs/API_Endpoint_Inventory.md")

METHOD_ORDER = ["get", "post", "put", "patch", "delete"]


def auth_text(operation: dict) -> str:
    return "Required" if operation.get("security") else "Not declared"


def collect_endpoints(openapi: dict) -> OrderedDict:
    groups = OrderedDict()

    for path, path_item in openapi.get("paths", {}).items():
        for method in METHOD_ORDER:
            operation = path_item.get(method)
            if not operation:
                continue

            tag = (operation.get("tags") or ["untagged"])[0]
            groups.setdefault(tag, [])
            groups[tag].append({
                "method": method.upper(),
                "path": path,
                "summary": operation.get("summary", ""),
                "operation_id": operation.get("operationId", ""),
                "auth": auth_text(operation),
            })

    return groups


def main():
    openapi = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    groups = collect_endpoints(openapi)

    total = sum(len(items) for items in groups.values())

    lines = []
    lines.append("# API Endpoint Inventory")
    lines.append("")
    lines.append("## 1. 문서 목적")
    lines.append("")
    lines.append("본 문서는 FastAPI에서 생성한 OpenAPI 원본(`docs/API_OpenAPI.json`)을 기준으로 Endpoint 목록을 자동 요약한 문서이다.")
    lines.append("")
    lines.append("## 2. Endpoint Summary")
    lines.append("")
    lines.append(f"- Total Endpoint Count: **{total}**")
    lines.append("")
    lines.append("| Tag | Count |")
    lines.append("|---|---:|")
    for tag, items in groups.items():
        lines.append(f"| {tag} | {len(items)} |")
    lines.append("")
    lines.append("## 3. Endpoint Inventory")
    lines.append("")

    for index, (tag, items) in enumerate(groups.items(), start=1):
        lines.append(f"### 3.{index} {tag}")
        lines.append("")
        lines.append("| Method | Endpoint | Summary | Operation ID | Auth |")
        lines.append("|---|---|---|---|---|")

        for item in items:
            lines.append(
                f"| `{item['method']}` | `{item['path']}` | {item['summary']} | `{item['operation_id']}` | {item['auth']} |"
            )

        lines.append("")

    OUT_PATH.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print(f"Updated: {OUT_PATH}")
    print(f"Total endpoints: {total}")


if __name__ == "__main__":
    main()
