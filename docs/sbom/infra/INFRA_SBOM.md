# Oceansbio 인프라 SBOM

## 생성 기준

| 항목 | 값 |
|---|---|
| 생성 시각 | `2026-05-20T03:27:22+00:00` |
| 기준 Compose | `/home/ubuntu/oceansbio/infra/docker-compose.yml` |
| Compose SHA-256 | `70a0395c162a7844be70f20effac03c9022b40b4520890f9a5b3303d6b25b6e0` |
| 범위 | Docker Compose 서비스, 이미지, 포트, 볼륨, 네트워크, env 파일명과 변수명 |
| 제외 | env 값, 인증서/키 원문, 이미지 내부 파일 원문 |

## 서비스 구성

| 서비스 | 컨테이너 | 이미지 | 포트 | Expose | env 파일 | 볼륨 |
|---|---|---|---|---|---|---|
| `api` | `api` | `oceansbio-caredio-api:latest` | - | `14000` | `infra/env/common.env`<br>`infra/env/api-worker.env`<br>`infra/env/api.env` | `bind:/home/ubuntu/oceansbio/infra/postgres/certs/ca.crt->/etc/ssl/postgres/ca.crt:ro`<br>`volume:nfs_data->/data/ecg-raw` |
| `blackbox-exporter` | `blackbox-exporter` | `prom/blackbox-exporter:v0.28.0` | - | `9115` | - | `bind:/home/ubuntu/oceansbio/infra/monitoring/blackbox.yml->/etc/blackbox/blackbox.yml:ro` |
| `celery-beat` | `celery-beat` | `oceansbio-caredio-worker:latest` | - | - | `infra/env/common.env`<br>`infra/env/api-worker.env` | `bind:/home/ubuntu/oceansbio/infra/postgres/certs/ca.crt->/etc/ssl/postgres/ca.crt:ro`<br>`volume:nfs_data->/data/ecg-raw` |
| `celery-worker` | `celery-worker` | `oceansbio-caredio-worker:latest` | - | - | `infra/env/common.env`<br>`infra/env/api-worker.env`<br>`infra/env/celery-worker.env` | `bind:/home/ubuntu/oceansbio/infra/postgres/certs/ca.crt->/etc/ssl/postgres/ca.crt:ro`<br>`volume:nfs_data->/data/ecg-raw` |
| `filebrowser` | `filebrowser` | `filebrowser/filebrowser:v2.63.2` | - | `14091` | - | `volume:nfs_data->/srv/nfs:ro`<br>`volume:filebrowser_config->/config` |
| `flower` | `flower` | `mher/flower:2.0.1` | - | `14070` | `infra/env/flower.env` | - |
| `grafana` | `grafana` | `grafana/grafana:13.0.1` | - | `14060` | `infra/env/grafana.env` | `volume:grafana_data->/var/lib/grafana`<br>`bind:/home/ubuntu/oceansbio/infra/monitoring/provisioning/datasources->/etc/grafana/provisioning/datasources:ro`<br>`bind:/home/ubuntu/oceansbio/infra/monitoring/provisioning/dashboards->/etc/grafana/provisioning/dashboards:ro`<br>`bind:/home/ubuntu/oceansbio/infra/monitoring/dashboards->/var/lib/grafana/dashboards:ro` |
| `jenkins` | `jenkins` | `oceansbio-jenkins:local` | - | `14050` | - | `volume:jenkins_home->/var/jenkins_home`<br>`bind:/home/ubuntu/oceansbio/apps/src->/home/ubuntu/oceansbio/apps/src`<br>`bind:/var/run/docker.sock->/var/run/docker.sock`<br>`bind:/home/ubuntu/oceansbio/infra->/home/ubuntu/oceansbio/infra:ro`<br>`bind:/home/ubuntu/oceansbio/apps->/home/ubuntu/oceansbio/apps` |
| `keycloak` | `keycloak` | `oceansbio-keycloak:signup-role-listener` | - | `14031` | `infra/env/keycloak.env` | `volume:keycloak_data->/opt/keycloak/data` |
| `loki` | `loki` | `grafana/loki:2.9.8` | - | `3100` | - | `bind:/home/ubuntu/oceansbio/infra/monitoring/loki-config.yml->/etc/loki/config.yml:ro`<br>`volume:loki_data->/loki` |
| `n8n` | `n8n` | `n8nio/n8n:2.17.8` | - | `14080` | `infra/env/n8n.env` | `volume:n8n_data->/home/node/.n8n` |
| `nfs` | `nfs` | `itsthenetwork/nfs-server-alpine:12` | `127.0.0.1:14090:2049/tcp` | - | - | `volume:nfs_data->/nfsshare` |
| `nginx` | `nginx` | `nginx:1.30.0` | `80:80/tcp`<br>`443:443/tcp` | - | - | `bind:/home/ubuntu/oceansbio/infra/nginx/nginx.conf->/etc/nginx/nginx.conf:ro`<br>`bind:/home/ubuntu/oceansbio/infra/nginx/conf.d->/etc/nginx/conf.d:ro`<br>`bind:/home/ubuntu/oceansbio/infra/nginx/snippets->/etc/nginx/snippets:ro`<br>`bind:/home/ubuntu/oceansbio/infra/nginx/includes->/etc/nginx/includes:ro`<br>`bind:/home/ubuntu/oceansbio/infra/nginx/certs->/etc/nginx/certs:ro`<br>`bind:/home/ubuntu/oceansbio/infra/nginx/.htpasswd->/etc/nginx/.htpasswd:ro`<br>`bind:/etc/letsencrypt->/etc/letsencrypt:ro`<br>`bind:/home/ubuntu/oceansbio/infra/nginx/html->/var/www/certbot:ro` |
| `node-exporter` | `node-exporter` | `prom/node-exporter:v1.11.1` | - | `9100` | - | `bind:/->/host:ro` |
| `postgres` | `postgres` | `oceansbio-postgres:local` | `127.0.0.1:14030:14030/tcp` | `14030` | `infra/env/postgres.env` | `volume:postgres_data->/var/lib/postgresql/data`<br>`bind:/home/ubuntu/oceansbio/infra/postgres/certs/ca.crt->/etc/postgres/certs/ca.crt:ro`<br>`bind:/home/ubuntu/oceansbio/infra/postgres/certs/server.crt->/etc/postgres/certs/server.crt:ro`<br>`bind:/home/ubuntu/oceansbio/infra/postgres/certs/server.key->/etc/postgres/certs/server.key:ro` |
| `prometheus` | `prometheus` | `prom/prometheus:v3.11.2` | - | `14061` | - | `bind:/home/ubuntu/oceansbio/infra/monitoring/prometheus.yml->/etc/prometheus/prometheus.yml:ro`<br>`volume:prometheus_data->/prometheus` |
| `promtail` | `promtail` | `grafana/promtail:2.9.8` | - | - | - | `bind:/home/ubuntu/oceansbio/infra/monitoring/promtail-config.yml->/etc/promtail/config.yml:ro`<br>`bind:/var/run/docker.sock->/var/run/docker.sock:ro`<br>`bind:/var/lib/docker/containers->/var/lib/docker/containers:ro`<br>`volume:promtail_positions->/tmp` |
| `redis` | `redis` | `redis:7.4.8-alpine` | - | `14020` | - | `volume:redis_data->/data` |

## 이미지 인벤토리

| 이미지 | 이미지 ID | 생성 시각 | 크기(bytes) | OS/Arch |
|---|---|---|---:|---|
| `filebrowser/filebrowser:v2.63.2` | `4dce87308b9f` | `2026-04-11T06:09:08.07971568Z` | 16511975 | `linux/amd64` |
| `grafana/grafana:13.0.1` | `0f86bada30d6` | `2026-04-17T01:19:35.960073948Z` | 346938629 | `linux/amd64` |
| `grafana/loki:2.9.8` | `8b5bd7748d0e` | `2024-05-03T07:52:28.971319785Z` | 24610058 | `linux/amd64` |
| `grafana/promtail:2.9.8` | `45d54f0ebd7a` | `2024-05-03T07:52:15.392482638Z` | 75425482 | `linux/amd64` |
| `itsthenetwork/nfs-server-alpine:12` | `7fa99ae65c23` | `2019-05-08T19:04:15.956145113Z` | 7794125 | `linux/amd64` |
| `mher/flower:2.0.1` | `51c3c3db5be3` | `2023-08-13T14:41:18.274115415Z` | 30688735 | `linux/amd64` |
| `n8nio/n8n:2.17.8` | `a50abe80b18e` | `2026-04-27T09:38:13.119852626Z` | 310067413 | `linux/amd64` |
| `nginx:1.30.0` | `55d1fb0944aa` | `2026-05-08T19:22:51.400186055Z` | 62964182 | `linux/amd64` |
| `oceansbio-caredio-api:latest` | `9265e5a22ba6` | `2026-05-20T03:22:14.258533828Z` | 333988637 | `linux/amd64` |
| `oceansbio-caredio-worker:latest` | `9265e5a22ba6` | `2026-05-20T03:22:14.258533828Z` | 333988637 | `linux/amd64` |
| `oceansbio-jenkins:local` | `f8a02a7625cc` | `2026-05-04T07:24:20.31911055Z` | 329765693 | `linux/amd64` |
| `oceansbio-keycloak:signup-role-listener` | `df3d9063b779` | `2026-05-12T08:19:52.778031873Z` | 236739844 | `linux/amd64` |
| `oceansbio-postgres:local` | `1e5ba51990e4` | `2026-04-29T05:05:54.016460544Z` | 565628531 | `linux/amd64` |
| `prom/blackbox-exporter:v0.28.0` | `e753ff9f3fc4` | `2025-12-06T13:27:37.484881828Z` | 17578325 | `linux/amd64` |
| `prom/node-exporter:v1.11.1` | `e9cff4fc67b1` | `2026-04-07T15:51:25.177329481Z` | 13309416 | `linux/amd64` |
| `prom/prometheus:v3.11.2` | `5550dc63da36` | `2026-04-13T12:34:36.298231524Z` | 152919276 | `linux/amd64` |
| `redis:7.4.8-alpine` | `7aec734b2bb2` | `2026-04-17T00:21:59.857043829Z` | 17256649 | `linux/amd64` |

## env 파일과 변수명

값은 포함하지 않고 파일명과 변수명만 기록합니다.

### `api`

- env 파일: `infra/env/common.env`, `infra/env/api-worker.env`, `infra/env/api.env`
- 변수명: -

### `celery-beat`

- env 파일: `infra/env/common.env`, `infra/env/api-worker.env`
- 변수명: -

### `celery-worker`

- env 파일: `infra/env/common.env`, `infra/env/api-worker.env`, `infra/env/celery-worker.env`
- 변수명: -

### `flower`

- env 파일: `infra/env/flower.env`
- 변수명: -

### `grafana`

- env 파일: `infra/env/grafana.env`
- 변수명: -

### `jenkins`

- env 파일: -
- 변수명: `JAVA_OPTS`, `JENKINS_OPTS`, `TZ`

### `keycloak`

- env 파일: `infra/env/keycloak.env`
- 변수명: `KC_HOSTNAME`, `KC_HOSTNAME_ADMIN`, `KC_HOSTNAME_STRICT`, `KC_HTTP_ENABLED`, `KC_HTTP_PORT`, `KC_PROXY_HEADERS`

### `loki`

- env 파일: -
- 변수명: `TZ`

### `n8n`

- env 파일: `infra/env/n8n.env`
- 변수명: -

### `nfs`

- env 파일: -
- 변수명: `SHARED_DIRECTORY`

### `postgres`

- env 파일: `infra/env/postgres.env`
- 변수명: -

## 산출물

- `INFRA_SBOM.md`: 사람이 읽는 인프라 SBOM 보고서
- `infra-compose-sbom.cdx.json`: CycloneDX 1.6 형식의 Compose 수준 SBOM

## 참고

이미지 내부 패키지 단위 SBOM은 `docs/SBOM/containers/*.cdx.json`에 별도로 생성했습니다.
