# SBOM 보고서

## 범위

이 문서는 `docs/SBOM` 아래에 보관된 SBOM 증적의 현재 상태를 요약합니다.

포함 항목:

- 현재 서버 Compose 이미지 17개에 대한 Syft 컨테이너 SBOM
- 백엔드 FastAPI/Worker Python requirements SBOM
- Flutter 클라이언트 SBOM과 취약점 점검 결과
- 서버 Compose 기준 인프라 SBOM
- 과거 컨테이너 SBOM 보관본

## 산출물 맵

| 영역 | 위치 | 증적 |
|---|---|---|
| 백엔드 | `docs/SBOM/backend/` | API, Worker, 통합 requirements CycloneDX JSON과 검증 보고서 |
| 컨테이너 이미지 | `docs/SBOM/containers/` | 현재 이미지별 Syft CycloneDX JSON |
| 과거 컨테이너 SBOM | `docs/SBOM/containers/legacy-2026-05-11/` | 이전 이미지 목록 기준 보관본 |
| 프론트엔드 | `docs/SBOM/frontend/` | Flutter SBOM과 취약점 점검 결과 |
| 인프라 | `docs/SBOM/infra/` | Compose 수준 SBOM과 상세 보고서 |
| 인덱스 | `docs/SBOM/SBOM_INDEX.md` | 파일 단위 목록과 검증 메모 |

## 현재 수량

| 유형 | 수량 |
|---|---:|
| 현재 Compose 이미지 | 17 |
| 현재 컨테이너 이미지 SBOM JSON | 17 |
| 백엔드 SBOM JSON | 3 |
| Flutter 클라이언트 SBOM JSON | 1 |
| 인프라 Compose SBOM JSON | 1 |
| 과거 컨테이너 이미지 SBOM JSON | 18 |
| 취약점 보고서 텍스트 | 1 |

## 검증 결과

1. Docker Desktop 재실행 후 Syft 1.44.0으로 현재 이미지 17개에 대한 컨테이너 SBOM을 새로 생성했습니다.
2. 백엔드 API/Worker SBOM을 새로 생성했고, 통합 SBOM까지 포함했습니다.
3. 서버 기준 인프라 SBOM을 최신 Compose 기준으로 반영했습니다.
4. 기존 영어 문서를 한국어 대상으로 다시 작성했습니다.
5. 기존 컨테이너 SBOM 중 현재 이미지 목록과 맞지 않는 산출물은 legacy 폴더에 보관했습니다.

## 남은 주의점

- `latest`, `local` 태그가 남아 있어 릴리스 증적으로는 digest pinning을 권장합니다.
- 백엔드 SBOM은 직접 requirements 기준이며 전이 의존성 lockfile SBOM은 아닙니다.
