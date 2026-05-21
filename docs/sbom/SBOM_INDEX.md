# SBOM 인덱스

이 문서는 `docs/SBOM` 아래에 있는 현재 SBOM 산출물과 검증 상태를 정리합니다.

## 디렉터리 구조

| 경로 | 용도 |
|---|---|
| `backend/` | FastAPI와 Celery Worker의 Python requirements SBOM |
| `containers/` | 현재 Docker 이미지별 Syft SBOM과 과거 컨테이너 SBOM 보관본 |
| `containers/legacy-2026-05-11/` | 이전 이미지 목록 기준 Syft 산출물 보관본 |
| `frontend/` | Flutter 클라이언트 SBOM과 취약점 점검 결과 |
| `infra/` | Docker Compose 수준 인프라 SBOM |
| `infra-images.txt` | 현재 서버 Compose 기준 이미지 목록 |
| `generation-guide.md` | 재생성 절차 |

## 현재 산출물

| 산출물 | 파일 | 컴포넌트/항목 수 | 비고 |
|---|---|---:|---|
| 백엔드 API SBOM | `backend/backend-api-sbom.cdx.json` | 58 | 직접 Python 의존성 |
| 백엔드 Worker SBOM | `backend/backend-worker-sbom.cdx.json` | 55 | 직접 Python 의존성 |
| 백엔드 통합 SBOM | `backend/backend-combined-sbom.cdx.json` | 77 | 중복 제거한 직접 Python 의존성 |
| 현재 컨테이너 이미지 SBOM | `containers/*.cdx.json` | 17개 파일 | Syft 1.44.0, 현재 이미지 기준 |
| 프론트엔드 SBOM | `frontend/flutter-client-sbom.cdx.json` | 130 | Flutter/Dart 의존성 |
| 인프라 Compose SBOM | `infra/infra-compose-sbom.cdx.json` | 35 | 서비스/이미지/볼륨/env 이름 |
| 과거 컨테이너 SBOM 보관본 | `containers/legacy-2026-05-11/` | 18개 파일 | 이전 이미지 목록 기준 |

## 현재 Compose 이미지

| 이미지 | SBOM 파일 | 컴포넌트 수 |
|---|---|---:|
| `filebrowser/filebrowser:v2.63.2` | `containers/filebrowser_filebrowser_v2.63.2.cdx.json` | 72 |
| `grafana/grafana:13.0.1` | `containers/grafana_grafana_13.0.1.cdx.json` | 1391 |
| `grafana/loki:2.9.8` | `containers/grafana_loki_2.9.8.cdx.json` | 485 |
| `grafana/promtail:2.9.8` | `containers/grafana_promtail_2.9.8.cdx.json` | 676 |
| `itsthenetwork/nfs-server-alpine:12` | `containers/itsthenetwork_nfs-server-alpine_12.cdx.json` | 2076 |
| `mher/flower:2.0.1` | `containers/mher_flower_2.0.1.cdx.json` | 1122 |
| `n8nio/n8n:2.17.8` | `containers/n8nio_n8n_2.17.8.cdx.json` | 4739 |
| `nginx:1.30.0` | `containers/nginx_1.30.0.cdx.json` | 728 |
| `oceansbio-caredio-api:latest` | `containers/oceansbio-caredio-api_latest.cdx.json` | 792 |
| `oceansbio-caredio-worker:latest` | `containers/oceansbio-caredio-worker_latest.cdx.json` | 792 |
| `oceansbio-jenkins:local` | `containers/oceansbio-jenkins_local.cdx.json` | 1397 |
| `oceansbio-keycloak:signup-role-listener` | `containers/oceansbio-keycloak_signup-role-listener.cdx.json` | 3352 |
| `oceansbio-postgres:local` | `containers/oceansbio-postgres_local.cdx.json` | 23269 |
| `prom/blackbox-exporter:v0.28.0` | `containers/prom_blackbox-exporter_v0.28.0.cdx.json` | 46 |
| `prom/node-exporter:v1.11.1` | `containers/prom_node-exporter_v1.11.1.cdx.json` | 52 |
| `prom/prometheus:v3.11.2` | `containers/prom_prometheus_v3.11.2.cdx.json` | 432 |
| `redis:7.4.8-alpine` | `containers/redis_7.4.8-alpine.cdx.json` | 452 |

## 검증 메모

- Docker Desktop과 Syft 1.44.0으로 현재 이미지 17개의 컨테이너 SBOM을 재생성했습니다.
- 백엔드 SBOM은 `fast_api/requirements_py310.txt`, `worker/requirements_py310.txt` 기준입니다.
- 인프라 SBOM은 서버 Compose 기준으로 생성했고 env 값은 포함하지 않았습니다.
- 과거 컨테이너 SBOM은 현재 이미지 목록과 태그가 달라 `legacy-2026-05-11/`에 보관했습니다.
