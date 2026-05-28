# 컨테이너 SBOM 상태

현재 서버 Compose 이미지 목록은 `current-images.txt`와 `../infra-images.txt`에 동일하게 기록했습니다.

Docker Desktop과 Syft 1.44.0을 사용해 현재 이미지 17개에 대한 CycloneDX SBOM을 새로 생성했습니다. 과거 Syft 산출물은 비교/감사용으로 `legacy-2026-05-11/` 아래에 보관했습니다.

## 현재 Compose 이미지 SBOM

| 이미지 | SBOM 파일 | 생성 여부 | 컴포넌트 수 |
|---|---|---:|---:|
| `filebrowser/filebrowser:v2.63.2` | `filebrowser_filebrowser_v2.63.2.cdx.json` | `true` | 72 |
| `grafana/grafana:13.0.1` | `grafana_grafana_13.0.1.cdx.json` | `true` | 1391 |
| `grafana/loki:2.9.8` | `grafana_loki_2.9.8.cdx.json` | `true` | 485 |
| `grafana/promtail:2.9.8` | `grafana_promtail_2.9.8.cdx.json` | `true` | 676 |
| `itsthenetwork/nfs-server-alpine:12` | `itsthenetwork_nfs-server-alpine_12.cdx.json` | `true` | 2076 |
| `mher/flower:2.0.1` | `mher_flower_2.0.1.cdx.json` | `true` | 1122 |
| `n8nio/n8n:2.17.8` | `n8nio_n8n_2.17.8.cdx.json` | `true` | 4739 |
| `nginx:1.30.0` | `nginx_1.30.0.cdx.json` | `true` | 728 |
| `oceansbio-caredio-api:latest` | `oceansbio-caredio-api_latest.cdx.json` | `true` | 792 |
| `oceansbio-caredio-worker:latest` | `oceansbio-caredio-worker_latest.cdx.json` | `true` | 792 |
| `oceansbio-jenkins:local` | `oceansbio-jenkins_local.cdx.json` | `true` | 1397 |
| `oceansbio-keycloak:signup-role-listener` | `oceansbio-keycloak_signup-role-listener.cdx.json` | `true` | 3352 |
| `oceansbio-postgres:local` | `oceansbio-postgres_local.cdx.json` | `true` | 23269 |
| `prom/blackbox-exporter:v0.28.0` | `prom_blackbox-exporter_v0.28.0.cdx.json` | `true` | 46 |
| `prom/node-exporter:v1.11.1` | `prom_node-exporter_v1.11.1.cdx.json` | `true` | 52 |
| `prom/prometheus:v3.11.2` | `prom_prometheus_v3.11.2.cdx.json` | `true` | 432 |
| `redis:7.4.8-alpine` | `redis_7.4.8-alpine.cdx.json` | `true` | 452 |

## 과거 컨테이너 SBOM 보관본

| 파일 | 컴포넌트 수 |
|---|---:|
| `legacy-2026-05-11/filebrowser_filebrowser_latest.cdx.json` | 72 |
| `legacy-2026-05-11/gcr_io_cadvisor_cadvisor_v0_49_1.cdx.json` | 360 |
| `legacy-2026-05-11/grafana_grafana_latest.cdx.json` | 1391 |
| `legacy-2026-05-11/grafana_loki_2_9_8.cdx.json` | 485 |
| `legacy-2026-05-11/grafana_promtail_2_9_8.cdx.json` | 3928 |
| `legacy-2026-05-11/itsthenetwork_nfs-server-alpine_latest.cdx.json` | 2076 |
| `legacy-2026-05-11/mher_flower_2_0.cdx.json` | 1165 |
| `legacy-2026-05-11/n8nio_n8n_latest.cdx.json` | 4739 |
| `legacy-2026-05-11/nginx_stable.cdx.json` | 3379 |
| `legacy-2026-05-11/oceansbio-caredio-api_latest.cdx.json` | 3146 |
| `legacy-2026-05-11/oceansbio-caredio-worker_latest.cdx.json` | 3146 |
| `legacy-2026-05-11/oceansbio-jenkins_local.cdx.json` | 9254 |
| `legacy-2026-05-11/oceansbio-postgres_local.cdx.json` | 23269 |
| `legacy-2026-05-11/prom_blackbox-exporter_latest.cdx.json` | 46 |
| `legacy-2026-05-11/prom_node-exporter_latest.cdx.json` | 52 |
| `legacy-2026-05-11/prom_prometheus_latest.cdx.json` | 432 |
| `legacy-2026-05-11/quay_io_keycloak_keycloak_25_0.cdx.json` | 3350 |
| `legacy-2026-05-11/redis_7-alpine.cdx.json` | 452 |
