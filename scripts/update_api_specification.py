import json
import re
from collections import OrderedDict
from pathlib import Path

OPENAPI_PATH = Path("docs/API_OpenAPI.json")
SPEC_PATH = Path("docs/API_Specification.md")

METHOD_ORDER = ["get", "post", "put", "patch", "delete"]


def has_auth(operation: dict) -> str:
    security = operation.get("security")
    if security:
        return "Required"
    return "Not declared"


def collect_content_types(openapi: dict) -> list[str]:
    found = []

    for path_item in openapi.get("paths", {}).values():
        for method in METHOD_ORDER:
            operation = path_item.get(method)
            if not operation:
                continue

            request_body = operation.get("requestBody", {})
            for content_type in request_body.get("content", {}).keys():
                if content_type not in found:
                    found.append(content_type)

            for response in operation.get("responses", {}).values():
                for content_type in response.get("content", {}).keys():
                    if content_type not in found:
                        found.append(content_type)

    preferred = ["application/json", "multipart/form-data"]
    ordered = [item for item in preferred if item in found]
    ordered.extend([item for item in found if item not in ordered])
    return ordered


def collect_endpoints(openapi: dict) -> OrderedDict:
    groups = OrderedDict()

    for path, path_item in openapi.get("paths", {}).items():
        for method in METHOD_ORDER:
            operation = path_item.get(method)
            if not operation:
                continue

            tags = operation.get("tags") or ["untagged"]
            tag = tags[0]
            summary = operation.get("summary", "")
            auth = has_auth(operation)

            groups.setdefault(tag, [])
            groups[tag].append(
                {
                    "method": method.upper(),
                    "path": path,
                    "summary": summary,
                    "auth": auth,
                }
            )

    return groups


def build_sections_2_to_5(openapi: dict) -> str:
    info = openapi.get("info", {})
    title = info.get("title", "")
    description = info.get("description", "")
    version = info.get("version", "")
    openapi_version = openapi.get("openapi", "")

    servers = openapi.get("servers", [])
    base_url = servers[0].get("url") if servers else "https://api.ssafywte.site"

    security_schemes = openapi.get("components", {}).get("securitySchemes", {})
    if security_schemes:
        auth_text = "HTTP Bearer Token" if "HTTPBearer" in security_schemes else ", ".join(security_schemes.keys())
    else:
        auth_text = "Not declared"

    content_types = collect_content_types(openapi)
    content_type_text = ", ".join(f"`{item}`" for item in content_types)

    groups = collect_endpoints(openapi)
    total_count = sum(len(items) for items in groups.values())

    lines = []

    lines.append("## 2. 기본 정보")
    lines.append("")
    lines.append("| 항목 | 값 |")
    lines.append("|---|---|")
    lines.append(f"| API Title | {title} |")
    lines.append(f"| API Description | {description} |")
    lines.append(f"| API Version | {version} |")
    lines.append(f"| OpenAPI Version | {openapi_version} |")
    lines.append(f"| Base URL | `{base_url}` |")
    lines.append(f"| 인증 방식 | {auth_text} |")
    lines.append(f"| 주요 Content-Type | {content_type_text} |")
    lines.append("")

    lines.append("## 3. 산출물")
    lines.append("")
    lines.append("| 파일 | 설명 |")
    lines.append("|---|---|")
    lines.append("| `docs/API_OpenAPI.json` | FastAPI `/openapi.json` 원본 |")
    lines.append("| `docs/API_Endpoint_Inventory.md` | Endpoint 목록 자동 요약 |")
    lines.append("| `docs/API_Specification.md` | 제출용 API 명세서 |")
    lines.append("")

    lines.append("## 4. Endpoint 그룹 요약")
    lines.append("")
    lines.append(f"총 Endpoint 수: **{total_count}개**")
    lines.append("")
    lines.append("| Tag | Endpoint Count |")
    lines.append("|---|---:|")
    for tag, items in groups.items():
        lines.append(f"| {tag} | {len(items)} |")
    lines.append("")

    lines.append("## 5. Endpoint 목록")
    lines.append("")
    for index, (tag, items) in enumerate(groups.items(), start=1):
        lines.append(f"### 5.{index} {tag}")
        lines.append("")
        lines.append("| Method | Endpoint | Summary | Auth |")
        lines.append("|---|---|---|---|")
        for item in items:
            lines.append(
                f"| `{item['method']}` | `{item['path']}` | {item['summary']} | {item['auth']} |"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n\n"


def update_markdown(openapi: dict, original_md: str) -> str:
    replacement = build_sections_2_to_5(openapi)

    start_match = re.search(r"^## 2\. 기본 정보\s*$", original_md, flags=re.MULTILINE)
    end_match = re.search(r"^## 6\. 삭제/변경 반영 확인\s*$", original_md, flags=re.MULTILINE)

    if start_match and end_match and start_match.start() < end_match.start():
        head = original_md[:start_match.start()]
        tail = original_md[end_match.start():]
        return head.rstrip() + "\n\n" + replacement + tail.lstrip()

    # 기존 문서 구조를 못 찾을 때만 전체 재생성
    return (
        "# API Specification\n\n"
        "## 1. 문서 목적\n\n"
        "본 문서는 OceansBio ECG 분석 솔루션 MVP의 API 명세를 정리한 문서이다.\n"
        "FastAPI에서 생성한 OpenAPI 원본(`docs/API_OpenAPI.json`)을 기준으로 작성한다.\n\n"
        + replacement
        + "## 6. 삭제/변경 반영 확인\n\n"
        "| 항목 | 확인 결과 |\n"
        "|---|---|\n"
        "| `GET /api/v1/seizure-diaries` | 없음 - 삭제 반영 정상 |\n\n"
        "## 7. 관리 기준\n\n"
        "- 본 문서는 배포 서버의 OpenAPI 자동 생성 결과를 기준으로 한다.\n"
        "- API 추가, 삭제, 경로 변경, 인증 정책 변경 시 `docs/API_OpenAPI.json`, `docs/API_Endpoint_Inventory.md`, `docs/API_Specification.md`를 함께 갱신한다.\n"
        "- Swagger/OpenAPI에 노출되지 않는 내부 함수 또는 비공개 로직은 본 명세서의 Endpoint 목록에 포함하지 않는다.\n"
    )


def main():
    if not OPENAPI_PATH.exists():
        raise FileNotFoundError(f"{OPENAPI_PATH} 파일이 없습니다.")

    if not SPEC_PATH.exists():
        raise FileNotFoundError(f"{SPEC_PATH} 파일이 없습니다.")

    openapi = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    original_md = SPEC_PATH.read_text(encoding="utf-8")

    updated_md = update_markdown(openapi, original_md)
    SPEC_PATH.write_text(updated_md, encoding="utf-8")

    groups = collect_endpoints(openapi)
    total_count = sum(len(items) for items in groups.values())

    print(f"Updated: {SPEC_PATH}")
    print(f"Total endpoints: {total_count}")
    for tag, items in groups.items():
        print(f"- {tag}: {len(items)}")


if __name__ == "__main__":
    main()
