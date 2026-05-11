# Caredio Backend SBOM Draft

## Document Metadata

| Field | Value |
|---|---|
| Document name | Caredio Backend SBOM |
| Project | caredio_backend |
| Application type | FastAPI backend with worker dependencies |
| SBOM format | Human-readable draft, CycloneDX/SPDX conversion recommended |
| Generated date | 2026-05-11 |
| Source files | `fast_api/requirements_py310.txt`, `worker/requirements_py310.txt` |
| Python version | 3.10 (base image `python:3.10-slim`) |
| License confidence | Package licenses imported from `licenses-api.json` and `licenses-worker.json`; unresolved entries remain `NOASSERTION` |

## Scope

- **Included**: FastAPI API service runtime dependencies, Celery worker runtime dependencies, infrastructure container images referenced by `docker-compose-local.yml`, and the first-party application code.
- **Excluded**: development-only tooling not declared in the requirements files (linters, IDE plugins), host OS packages outside the container, and frontend assets.
- **Test scope note**: `pytest==8.4.2` is declared in the API requirements and is therefore included; if pytest is intended to be dev-only, it should be moved to a separate `requirements-dev.txt` and excluded from the production SBOM.

## Supplier & Security Contact

| Field | Value |
|---|---|
| Supplier | SSAFY S14P31S304 |
| Repository | https://lab.ssafy.com/s14-final/S14P31S304 |
| Security contact | (TODO: fill in team security email or issue tracker URL for vulnerability disclosure) |
| Distribution | Internal deployment only, no external redistribution |

## Notes

- This draft lists packages declared in the backend requirements files.
- `Declared in` indicates which requirements file references the package.
- `Relationship` is marked as `declared` because the requirements files contain a mix of direct and pinned transitive dependencies.
- Former range constraints have been resolved to exact installed versions in the requirements files.
- For official submission, generate CycloneDX JSON or SPDX JSON from a clean locked environment and attach this document as a review summary.

## First-party Components

| Component | Version (commit SHA) | Type | Source | License | Notes |
|---|---|---|---|---|---|
| caredio-fast-api | `31d8a4a7d0ba66fd1171a390fa68e375a18c3b69` | Application | `fast_api/` | Proprietary / Internal | FastAPI service entrypoint `fast_api.main:app` |
| caredio-worker | `31d8a4a7d0ba66fd1171a390fa68e375a18c3b69` | Application | `worker/` | Proprietary / Internal | Celery worker entrypoint `worker.celery_app` |

> Commit SHA captured at SBOM generation. Refresh both rows on every release build via `git rev-parse HEAD`.

## System / Runtime Dependencies

These are not on PyPI but are part of the deployed surface and should be scanned alongside Python dependencies.

| Component | Version | Type | Source | Purpose | Notes |
|---|---|---|---|---|---|
| Python | 3.10 (slim) | Container base | `python:3.10-slim` (Docker Hub) | Runtime for API and worker | Pin to a specific patch (e.g. `python:3.10.14-slim`) to make the SBOM reproducible |
| Debian | 12 (bookworm) | OS in base image | Underlying `python:3.10-slim` | Container OS | OS-level CVEs apply; scan with Trivy/Grype |
| PostgreSQL | 15-alpine | Container image | `postgres:15-alpine` | Application + Keycloak database | |
| Redis | 7-alpine | Container image | `redis:7-alpine` | Celery broker / backend | |
| Keycloak | 24.0 | Container image | `quay.io/keycloak/keycloak:24.0` | IAM | Keycloak 24.x is on the older side; check upstream advisories |
| Flower | 2.0 | Container image | `mher/flower:2.0` | Celery monitoring | Dev/observability only |

## Components

| Component | Version | Type | Relationship | Declared in | License | PURL |
|---|---:|---|---|---|---|---|
| alembic | 1.17.0 | PyPI package | declared | fast_api, worker | MIT | pkg:pypi/alembic@1.17.0 |
| amqp | 5.3.1 | PyPI package | declared | fast_api, worker | BSD License | pkg:pypi/amqp@5.3.1 |
| annotated-types | 0.7.0 | PyPI package | declared | fast_api, worker | MIT License | pkg:pypi/annotated-types@0.7.0 |
| anyio | 4.11.0 | PyPI package | declared | fast_api | MIT | pkg:pypi/anyio@4.11.0 |
| async-timeout | 5.0.1 | PyPI package | declared | fast_api | Apache Software License | pkg:pypi/async-timeout@5.0.1 |
| billiard | 4.2.2 | PyPI package | declared | fast_api, worker | BSD License | pkg:pypi/billiard@4.2.2 |
| boto3 | 1.43.5 | PyPI package | declared | fast_api, worker | Apache-2.0 | pkg:pypi/boto3@1.43.5 |
| catboost | 1.2.8 | PyPI package | declared | worker | Apache License, Version 2.0 | pkg:pypi/catboost@1.2.8 |
| celery | 5.5.3 | PyPI package | declared | fast_api, worker | BSD License | pkg:pypi/celery@5.5.3 |
| certifi | 2026.4.22 / 2025.10.5 | PyPI package | declared | fast_api, worker | Mozilla Public License 2.0 (MPL 2.0) | pkg:pypi/certifi |
| cffi | 2.0.0 | PyPI package | declared | fast_api | MIT | pkg:pypi/cffi@2.0.0 |
| charset-normalizer | 3.4.4 | PyPI package | declared | worker | MIT | pkg:pypi/charset-normalizer@3.4.4 |
| click | 8.3.0 | PyPI package | declared | fast_api, worker | BSD-3-Clause | pkg:pypi/click@8.3.0 |
| click-didyoumean | 0.3.1 | PyPI package | declared | fast_api, worker | MIT License | pkg:pypi/click-didyoumean@0.3.1 |
| click-plugins | 1.1.1.2 | PyPI package | declared | fast_api, worker | BSD License | pkg:pypi/click-plugins@1.1.1.2 |
| click-repl | 0.3.0 | PyPI package | declared | fast_api, worker | MIT | pkg:pypi/click-repl@0.3.0 |
| colorama | 0.4.6 | PyPI package | declared | fast_api, worker | BSD License | pkg:pypi/colorama@0.4.6 |
| contourpy | 1.1.1 | PyPI package | declared | worker | BSD License | pkg:pypi/contourpy@1.1.1 |
| cryptography | 47.0.0 | PyPI package | declared | fast_api | Apache-2.0 OR BSD-3-Clause | pkg:pypi/cryptography@47.0.0 |
| cycler | 0.12.1 | PyPI package | declared | worker | BSD License | pkg:pypi/cycler@0.12.1 |
| dotenv | 0.9.9 | PyPI package | declared | fast_api | UNKNOWN | pkg:pypi/dotenv@0.9.9 |
| ecdsa | 0.19.2 | PyPI package | declared | fast_api | MIT | pkg:pypi/ecdsa@0.19.2 |
| exceptiongroup | 1.3.1 | PyPI package | declared | fast_api | MIT License | pkg:pypi/exceptiongroup@1.3.1 |
| fastapi | 0.119.0 | PyPI package | declared | fast_api, worker | MIT License | pkg:pypi/fastapi@0.119.0 |
| fonttools | 4.60.1 | PyPI package | declared | worker | MIT | pkg:pypi/fonttools@4.60.1 |
| greenlet | 3.2.4 | PyPI package | declared | fast_api, worker | MIT AND Python-2.0 | pkg:pypi/greenlet@3.2.4 |
| h11 | 0.16.0 | PyPI package | declared | fast_api | MIT License | pkg:pypi/h11@0.16.0 |
| httpcore | 1.0.9 | PyPI package | declared | fast_api | BSD-3-Clause | pkg:pypi/httpcore@1.0.9 |
| httpx | 0.28.1 | PyPI package | declared | fast_api | BSD License | pkg:pypi/httpx@0.28.1 |
| idna | 3.11 | PyPI package | declared | fast_api, worker | BSD-3-Clause | pkg:pypi/idna@3.11 |
| joblib | 1.5.2 | PyPI package | declared | worker | BSD License | pkg:pypi/joblib@1.5.2 |
| kiwisolver | 1.4.9 | PyPI package | declared | worker | BSD License | pkg:pypi/kiwisolver@1.4.9 |
| kombu | 5.5.4 | PyPI package | declared | fast_api, worker | BSD License | pkg:pypi/kombu@5.5.4 |
| lightgbm | 4.6.0 | PyPI package | declared | worker | MIT License | pkg:pypi/lightgbm@4.6.0 |
| Mako | 1.3.10 | PyPI package | declared | fast_api, worker | MIT License | pkg:pypi/mako@1.3.10 |
| MarkupSafe | 3.0.3 | PyPI package | declared | fast_api, worker | BSD-3-Clause | pkg:pypi/markupsafe@3.0.3 |
| matplotlib | 3.10.7 | PyPI package | declared | worker | Python Software Foundation License | pkg:pypi/matplotlib@3.10.7 |
| neurokit2 | 0.2.12 | PyPI package | declared | worker | MIT License | pkg:pypi/neurokit2@0.2.12 |
| numpy | 2.2.6 / 1.26.4 | PyPI package | declared | fast_api, worker | BSD License | pkg:pypi/numpy |
| packaging | 25.0 | PyPI package | declared | fast_api, worker | Apache Software License; BSD License | pkg:pypi/packaging@25.0 |
| pandas | 2.3.3 | PyPI package | declared | worker | BSD License | pkg:pypi/pandas@2.3.3 |
| pillow | 12.0.0 | PyPI package | declared | worker | MIT-CMU | pkg:pypi/pillow@12.0.0 |
| prompt_toolkit | 3.0.52 | PyPI package | declared | fast_api, worker | BSD License | pkg:pypi/prompt-toolkit@3.0.52 |
| psycopg2-binary | 2.9.11 | PyPI package | declared | fast_api, worker | GNU Library or Lesser General Public License (LGPL) | pkg:pypi/psycopg2-binary@2.9.11 |
| pyasn1 | 0.6.3 | PyPI package | declared | fast_api | BSD-2-Clause | pkg:pypi/pyasn1@0.6.3 |
| pycparser | 3.0 | PyPI package | declared | fast_api | BSD-3-Clause | pkg:pypi/pycparser@3.0 |
| pydantic | 2.12.3 | PyPI package | declared | fast_api, worker | MIT | pkg:pypi/pydantic@2.12.3 |
| pydantic_core | 2.41.4 | PyPI package | declared | fast_api, worker | MIT | pkg:pypi/pydantic-core@2.41.4 |
| pydantic-settings | 2.11.0 | PyPI package | declared | fast_api, worker | MIT | pkg:pypi/pydantic-settings@2.11.0 |
| PyJWT[crypto] | 2.12.1 | PyPI package | declared | fast_api | MIT | pkg:pypi/pyjwt@2.12.1 |
| pyparsing | 3.2.5 | PyPI package | declared | worker | MIT | pkg:pypi/pyparsing@3.2.5 |
| pytest | 8.4.2 | PyPI package | declared | fast_api | MIT License | pkg:pypi/pytest@8.4.2 |
| python-dateutil | 2.9.0.post0 | PyPI package | declared | fast_api, worker | Apache Software License; BSD License | pkg:pypi/python-dateutil@2.9.0.post0 |
| python-dotenv | 1.1.1 | PyPI package | declared | fast_api, worker | BSD License | pkg:pypi/python-dotenv@1.1.1 |
| python-jose | 3.5.0 | PyPI package | declared | fast_api | MIT License | pkg:pypi/python-jose@3.5.0 |
| python-multipart | 0.0.20 | PyPI package | declared | fast_api | Apache-2.0 | pkg:pypi/python-multipart@0.0.20 |
| pytz | 2025.2 | PyPI package | declared | worker | MIT License | pkg:pypi/pytz@2025.2 |
| pywavelets | 1.4.1 | PyPI package | declared | worker | MIT License | pkg:pypi/pywavelets@1.4.1 |
| redis | 7.0.0 | PyPI package | declared | fast_api, worker | MIT | pkg:pypi/redis@7.0.0 |
| rsa | 4.9.1 | PyPI package | declared | fast_api | Apache Software License | pkg:pypi/rsa@4.9.1 |
| scikit-learn | 1.7.2 | PyPI package | declared | worker | BSD-3-Clause | pkg:pypi/scikit-learn@1.7.2 |
| scipy | 1.10.1 | PyPI package | declared | worker | BSD License | pkg:pypi/scipy@1.10.1 |
| six | 1.17.0 | PyPI package | declared | fast_api, worker | MIT License | pkg:pypi/six@1.17.0 |
| sniffio | 1.3.1 | PyPI package | declared | fast_api | Apache Software License; MIT License | pkg:pypi/sniffio@1.3.1 |
| SQLAlchemy | 2.0.44 | PyPI package | declared | fast_api, worker | MIT | pkg:pypi/sqlalchemy@2.0.44 |
| starlette | 0.48.0 | PyPI package | declared | fast_api | BSD-3-Clause | pkg:pypi/starlette@0.48.0 |
| structlog | 25.5.0 | PyPI package | declared | fast_api, worker | MIT OR Apache-2.0 | pkg:pypi/structlog@25.5.0 |
| threadpoolctl | 3.6.0 | PyPI package | declared | worker | BSD License | pkg:pypi/threadpoolctl@3.6.0 |
| tomli | 2.4.1 | PyPI package | declared | fast_api | NOASSERTION | pkg:pypi/tomli@2.4.1 |
| typing_extensions | 4.15.0 | PyPI package | declared | fast_api, worker | PSF-2.0 | pkg:pypi/typing-extensions@4.15.0 |
| typing-inspection | 0.4.2 | PyPI package | declared | fast_api, worker | MIT | pkg:pypi/typing-inspection@0.4.2 |
| tzdata | 2025.2 | PyPI package | declared | fast_api, worker | Apache Software License | pkg:pypi/tzdata@2025.2 |
| urllib3 | 2.5.0 | PyPI package | declared | worker | MIT | pkg:pypi/urllib3@2.5.0 |
| uvicorn | 0.38.0 | PyPI package | declared | fast_api | BSD-3-Clause | pkg:pypi/uvicorn@0.38.0 |
| vine | 5.1.0 | PyPI package | declared | fast_api, worker | BSD License | pkg:pypi/vine@5.1.0 |
| wcwidth | 0.2.14 | PyPI package | declared | fast_api, worker | NOASSERTION | pkg:pypi/wcwidth@0.2.14 |
| websockets | 16.0 | PyPI package | declared | fast_api | BSD-3-Clause | pkg:pypi/websockets@16.0 |

## Version Conflicts & Reproducibility Risks

### Cross-environment version drift

| Component | fast_api version | worker version | Risk |
|---|---:|---:|---|
| certifi | 2026.4.22 | 2025.10.5 | Different CA bundles between API and worker; older bundle may distrust newer issuers or still trust revoked roots |
| numpy | 2.2.6 | 1.26.4 | Major-version drift; worker uses NumPy 1.x because catboost/lightgbm/scipy 1.10 require the legacy ABI. Verify before any unification attempt |

### Former range constraints now pinned

These constraints were resolved against the installed environments on 2026-05-11 and pinned in `requirements_py310.txt` so future builds do not silently drift. Regenerate the CycloneDX artifacts from a healthy environment before official submission.

| Component | Constraint | Resolved (fast_api `.venv`) | Resolved (worker `.venv-worker`) | Declared in |
|---|---|---|---|---|
| boto3 | formerly `>=1.34.0`, now `==1.43.5` | 1.43.5 | 1.43.5 | fast_api, worker |
| PyJWT[crypto] | formerly `>=2.10,<3`, now `==2.12.1` | 2.12.1 | - | fast_api |
| pytest | formerly `>=8,<9`, now `==8.4.2` | 8.4.2 | - | fast_api |
| websockets | formerly `>=11.0`, now `==16.0` | 16.0 | - | fast_api |

### Duplicate JWT stacks

Both `python-jose==3.5.0` and `PyJWT[crypto]==2.12.1` are declared in the API. Static `grep` of `fast_api/` finds no `import jose` / `from jose` usage - the team has chosen to keep python-jose for now, but it can be removed without code changes if the decision is revisited.

## Known Vulnerabilities

Source: `pip-audit` run on 2026-05-11 against `fast_api/requirements_py310.txt` and `worker/requirements_py310.txt`. Raw JSON output is in [`pip-audit-api.json`](pip-audit-api.json) and [`pip-audit-worker.json`](pip-audit-worker.json).

### fast_api service

| Component | Version | CVE | Fixed in | Summary |
|---|---|---|---|---|
| starlette | 0.48.0 | CVE-2025-62727 | 0.49.1 | Unauthenticated DoS via crafted HTTP Range header causing quadratic-time `FileResponse` Range parsing |
| mako | 1.3.10 | CVE-2026-44307 | 1.3.12 | Windows path traversal in `Template.__init__` via backslash-style URIs bypassing the posixpath check |
| python-dotenv | 1.1.1 | CVE-2026-28684 | 1.2.2 | `set_key()` / `unset_key()` follow symlinks; local attacker can overwrite arbitrary files via crafted `.env` |
| python-multipart | 0.0.20 | CVE-2026-24486 | 0.0.22 | Path traversal when `UPLOAD_DIR` + `UPLOAD_KEEP_FILENAME=True` |
| python-multipart | 0.0.20 | CVE-2026-40347 | 0.0.26 | DoS via large preamble/epilogue sections in `multipart/form-data` |
| python-multipart | 0.0.20 | CVE-2026-42561 | 0.0.27 | DoS via unbounded header parsing in `MultipartParser` |
| pytest | 8.4.2 | CVE-2025-71176 | 9.0.3 | Local DoS / privilege-escalation via predictable `/tmp/pytest-of-{user}` directory (test-only impact) |

### worker service

| Component | Version | CVE | Fixed in | Summary |
|---|---|---|---|---|
| fonttools | 4.60.1 | CVE-2025-66034 | 4.60.2 | Arbitrary file write -> RCE in `fontTools.varLib` when processing a malicious `.designspace` |
| mako | 1.3.10 | CVE-2026-44307 | 1.3.12 | Windows path traversal (same as API) |
| pillow | 12.0.0 | CVE-2026-25990 | 12.1.1 | Out-of-bounds write when loading a crafted PSD image |
| pillow | 12.0.0 | CVE-2026-40192 | 12.2.0 | Decompression-bomb DoS when decoding FITS images |
| pillow | 12.0.0 | CVE-2026-42308 | 12.2.0 | Integer overflow in glyph advance tracking |
| pillow | 12.0.0 | CVE-2026-42309 | 12.2.0 | Heap buffer issue via nested coordinate lists in `ImagePath`/`ImageDraw` |
| pillow | 12.0.0 | CVE-2026-42310 | 12.2.0 | DoS via malicious PDF causing 100% CPU hang |
| pillow | 12.0.0 | CVE-2026-42311 | 12.2.0 | Memory corruption / possible RCE via malicious PSD |
| python-dotenv | 1.1.1 | CVE-2026-28684 | 1.2.2 | Symlink follow on `.env` rewrite (same as API) |
| urllib3 | 2.5.0 | CVE-2025-66418 | 2.6.0 | DoS via long chained `Content-Encoding` algorithms |
| urllib3 | 2.5.0 | CVE-2025-66471 | 2.6.0 | Issue in streaming API for large HTTP responses |
| urllib3 | 2.5.0 | CVE-2026-21441 | 2.6.3 | Additional streaming-API vulnerability |
| starlette | 0.48.0 | CVE-2025-62727 | 0.49.1 | Range-header DoS (same as API) |

### Triage notes

- **Highest-impact fixes**: `fonttools >= 4.60.2` (RCE in worker), `pillow >= 12.2.0` (multiple image-parser CVEs in worker), `starlette >= 0.49.1` (unauthenticated DoS in API), `python-multipart >= 0.0.27` (path traversal + DoS in API uploads).
- **Caveat for `python-multipart`**: CVE-2026-24486 only triggers when the upload code sets `UPLOAD_KEEP_FILENAME=True`. Verify the upload-handling code path before discounting it.
- **`pytest` CVE-2025-71176** is test-environment-only. If pytest is moved to a dev-only requirements file, this finding can be dropped from the production SBOM.
- **No CVEs reported** for `python-jose 3.5.0`, `ecdsa 0.19.2`, `cryptography 47.0.0`, `scipy 1.10.1`, or `keycloak 24.0` by pip-audit in this run. Maintenance concerns for python-jose/ecdsa still apply - see watchlist below.
- **Container OS layer** is covered separately by `grype` - see [Container Image Vulnerabilities](#container-image-vulnerabilities-grype) below.

## Container Image Vulnerabilities (grype)

Source: `grype` v0.112.0 run on 2026-05-11 against the five container images referenced by `docker-compose-local.yml`. Raw JSON output is in [`grype-python-3.10-slim.json`](grype-python-3.10-slim.json), [`grype-postgres-15-alpine.json`](grype-postgres-15-alpine.json), [`grype-redis-7-alpine.json`](grype-redis-7-alpine.json), [`grype-keycloak-24.0.json`](grype-keycloak-24.0.json), [`grype-flower-2.0.json`](grype-flower-2.0.json).

### Severity distribution

| Image | Total | Critical | High | Medium | Low | Negligible |
|---|---:|---:|---:|---:|---:|---:|
| `python:3.10-slim` (API/worker base) | 153 | 4 | 24 | 56 | 11 | 58 |
| `postgres:15-alpine` | 45 | 2 | 20 | 22 | 1 | 0 |
| `redis:7-alpine` | 5 | 0 | 0 | 3 | 2 | 0 |
| `quay.io/keycloak/keycloak:24.0` | 224 | 0 | 47 | 121 | 55 | 1 |
| `mher/flower:2.0` | 129 | 9 | 40 | 68 | 11 | 1 |
| **Total** | **556** | **15** | **131** | **270** | **80** | **60** |

### Critical CVEs with available fixes

| Image | Package | Version | CVE | Fixed in |
|---|---|---|---|---|
| python:3.10-slim | openssl | 3.5.5 | CVE-2026-31789 | 3.5.6 |
| postgres:15-alpine | go stdlib | 1.24.6 | CVE-2026-27143 | 1.25.9 |
| postgres:15-alpine | go stdlib | 1.24.6 | CVE-2025-68121 | 1.24.13 |
| mher/flower:2.0 | libcrypto3 / libssl3 | 3.1.2-r0 | CVE-2024-5535 | 3.1.6-r0 |
| mher/flower:2.0 | krb5-libs | 1.20.1-r1 | CVE-2024-37371 | 1.20.2-r1 |
| mher/flower:2.0 | libexpat | 2.5.0-r1 | CVE-2024-45491, CVE-2024-45492 | 2.6.3-r0 |
| mher/flower:2.0 | sqlite-libs | 3.41.2-r2 | CVE-2025-6965 | 3.41.2-r4 |
| mher/flower:2.0 | python | 3.11.4 | CVE-2025-4517 | 3.11.10 |

### Per-image triage

**`mher/flower:2.0`** - the worst offender. 9 critical and 40 high CVEs, mostly because the image is built on an old Alpine release with libssl3 3.1.2 (2023), libexpat 2.5.0 (2023), and a Python 3.11.4 from 2023. Flower is only used for Celery monitoring in development; for production, **either pin to a newer tag (`mher/flower:2.0.1` or newer) and re-scan, or remove the service entirely from the production compose file**.

**`quay.io/keycloak/keycloak:24.0`** - 47 high CVEs, with fixes available in keycloak 24.0.7+, 24.0.9, and the 26.x line. Notable CVE clusters in `keycloak-services` and `keycloak-saml-core`. Plan an upgrade to the current LTS (26.x) before any external exposure.

**`python:3.10-slim`** - 4 critical / 24 high. The bulk comes from recently-disclosed OpenSSL 3.5.5 CVEs (CVE-2026-31789 critical, plus seven highs). Mitigation: rebuild the image once Debian publishes a `python:3.10-slim` with the patched libssl, or pin a digest of a known-good rebuild. The `jaraco-context` and `wheel` highs are in build-tooling that does not run at request time.

**`postgres:15-alpine`** - 22 critical/high. Findings are concentrated in a Go binary embedded in the image (grype detects it as `stdlib go1.24.6`). Verify whether this is part of an extension or tool that is actually used; if not, mitigation is to upgrade to the latest 15-alpine digest.

**`redis:7-alpine`** - clean (no critical or high). Lowest-risk component in the stack.

### Caveats

- Grype severity uses the upstream advisory rating; severity may not reflect exploitability in the deployed configuration (e.g. Keycloak `keycloak-saml-core` findings only matter if SAML is enabled - the current Keycloak realm config should be checked).
- Findings without a fix entry (`state != fixed`) were excluded from the "Critical CVEs" table - they're still present in the raw JSON.
- These results reflect the image digests pulled on 2026-05-11. Re-pull and re-scan before each submission since base images are frequently rebuilt.

## End-of-Life / Deprecation Watchlist

| Component | Issue |
|---|---|
| Python 3.10 | Upstream end-of-life October 2026; plan migration to 3.11+ before deployment renewal |
| python-jose | De-facto unmaintained; replace with PyJWT |
| dotenv (0.9.9) | This is the legacy `dotenv` package on PyPI - it is **not** `python-dotenv` and is generally considered a typosquat / abandoned shim. Both `dotenv==0.9.9` and `python-dotenv==1.1.1` are declared in `fast_api`. Verify whether the bare `dotenv` is actually imported anywhere; if not, remove it |
| ecdsa | Pure-Python, will not receive timing-attack hardening upstream |

## License Compliance Status

Source: `pip-licenses` run on 2026-05-11 against `.venv` (API) and `.venv-worker`. Raw JSON output is in [`licenses-api.json`](licenses-api.json) and [`licenses-worker.json`](licenses-worker.json).

### Distribution summary

Permissive licenses (MIT, BSD, Apache, PSF, ISC) account for ~95% of installed packages in both environments. No GPL / AGPL components were detected. The non-permissive exceptions are listed below.

### Copyleft / weak-copyleft watchlist

| Component | Version | License | Environment | Risk for proprietary distribution |
|---|---|---|---|---|
| psycopg2-binary | 2.9.11 | LGPL | API + worker | LGPL is compatible with proprietary apps when used as a dynamically-linked library, which is how Python imports work. Document the usage mode in the SBOM submission. |
| chardet | 5.2.0 | LGPLv2+ | API (transitive) | Transitive only; same LGPL dynamic-link reasoning applies. Verify still pulled in by an actually-used dependency. |
| certifi | 2026.4.22 / 2025.10.5 | MPL 2.0 | API + worker | MPL is file-level copyleft; bundling the unmodified package is fine for an internal-only distribution. |
| fqdn | 1.5.1 | MPL 2.0 | API (transitive) | Same MPL reasoning as certifi. |

### Anomaly

| Component | Version | License field | Note |
|---|---|---|---|
| dotenv | 0.9.9 | `UNKNOWN` | Package has no declared license metadata, reinforcing the typosquat / abandoned-shim suspicion. Recommend replacing with `python-dotenv` only (the team has chosen to leave it for now; revisit before public release). |

### First-party

`caredio-fast-api` and `caredio-worker` are marked **Proprietary / Internal** - no public distribution. No `LICENSE` file is committed at the repo root, which is consistent with the chosen status; add one if the project is ever externalized.

## Generated Artifacts

| File | Source | Notes |
|---|---|---|
| [`sbom-fastapi-api.cdx.json`](sbom-fastapi-api.cdx.json) | `cyclonedx-py environment` from `.venv` + `scripts/inject_sbom_hashes.py` | 108 components, each with a SHA-256 hash sourced from PyPI (manylinux/x86_64 wheel preferred, then pure wheel, then sdist). |
| [`sbom-fastapi-worker.cdx.json`](sbom-fastapi-worker.cdx.json) | `cyclonedx-py environment` from `.venv-worker` + `scripts/inject_sbom_hashes.py` | 108 components, each with a SHA-256 hash sourced from PyPI (same selection rule). |
| [`pip-audit-api.json`](pip-audit-api.json) | `pip-audit -r fast_api/requirements_py310.txt` | 7 vulnerabilities across 5 packages |
| [`pip-audit-worker.json`](pip-audit-worker.json) | `pip-audit -r worker/requirements_py310.txt` | 13 vulnerabilities across 6 packages |
| [`licenses-api.json`](licenses-api.json) | `pip-licenses` in `.venv` | 102 packages enumerated (includes dev deps installed in venv) |
| [`licenses-worker.json`](licenses-worker.json) | `pip-licenses` in `.venv-worker` | 84 packages enumerated |
| [`grype-python-3.10-slim.json`](grype-python-3.10-slim.json) | `grype python:3.10-slim` | 153 findings (4 critical / 24 high) |
| [`grype-postgres-15-alpine.json`](grype-postgres-15-alpine.json) | `grype postgres:15-alpine` | 45 findings (2 critical / 20 high) |
| [`grype-redis-7-alpine.json`](grype-redis-7-alpine.json) | `grype redis:7-alpine` | 5 findings (no critical/high) |
| [`grype-keycloak-24.0.json`](grype-keycloak-24.0.json) | `grype quay.io/keycloak/keycloak:24.0` | 224 findings (47 high) |
| [`grype-flower-2.0.json`](grype-flower-2.0.json) | `grype mher/flower:2.0` | 129 findings (9 critical / 40 high) |

## Outstanding Finalization Steps

Done in this revision:
- [x] CycloneDX JSON generated for both services from `cyclonedx-py environment`, then enriched with SHA-256 hashes via `scripts/inject_sbom_hashes.py` (108/108 components in each).
- [x] `pip-audit` results folded into Known Vulnerabilities.
- [x] `pip-licenses` results folded into License Compliance Status.
- [x] `grype` scans run against all five container images; results folded into Container Image Vulnerabilities.
- [x] Range constraints resolved and pinned in `requirements_py310.txt`.
- [x] First-party commit SHA recorded.
- [x] Component hashes added (NTIA minimum element).

Still needed before official submission:
1. **Re-run hash injection inside a Linux container** (or pass `--platform manylinux2014_x86_64` to a pip-report-based generator) if the submission target requires hashes of the *exact* wheels installed in the Docker image rather than the manylinux/pure-wheel hashes pulled from PyPI here. The current approach matches what gets installed for the vast majority of pure-Python packages but may differ for native-extension packages on edge platforms.
2. **Triage the multipart CVEs** by checking whether the upload handler sets `UPLOAD_KEEP_FILENAME=True`.
3. **Address critical container findings** - at minimum: pin a newer `mher/flower` tag (or drop the service from production compose), plan a Keycloak 24 -> 26.x upgrade, and rebuild after Debian publishes the OpenSSL 3.5.6 patch for `python:3.10-slim`.
4. **Fill in the Security contact** in the Supplier table.
5. **Sign / attest** the final SBOM artifact if the submission process requires it.

## Reproduction Commands

The commands used on 2026-05-11. Re-run before each submission so the artifacts and this document stay in sync.

```bash
# One-time tool install (already done in .venv and .venv-worker)
.venv/Scripts/python.exe         -m pip install cyclonedx-bom pip-audit pip-licenses
.venv-worker/Scripts/python.exe  -m pip install pip-audit pip-licenses

# CycloneDX SBOMs (run inside each venv so installed versions are captured)
.venv/Scripts/python.exe        -m cyclonedx_py environment -o docs/sbom-fastapi-api.cdx.json
.venv-worker/Scripts/python.exe -m cyclonedx_py environment -o docs/sbom-fastapi-worker.cdx.json

# Inject SHA-256 hashes from PyPI (NTIA minimum-element requirement)
.venv/Scripts/python.exe scripts/inject_sbom_hashes.py \
    docs/sbom-fastapi-api.cdx.json docs/sbom-fastapi-worker.cdx.json

# Vulnerability scan (Python deps)
.venv/Scripts/python.exe -m pip_audit -r fast_api/requirements_py310.txt -f json -o docs/pip-audit-api.json
.venv/Scripts/python.exe -m pip_audit -r worker/requirements_py310.txt   -f json -o docs/pip-audit-worker.json

# Container image vulnerability scan (grype installed via `winget install Anchore.Grype`)
GRYPE="$LOCALAPPDATA/Microsoft/WinGet/Packages/Anchore.Grype_Microsoft.Winget.Source_8wekyb3d8bbwe/grype.exe"
"$GRYPE" python:3.10-slim                  -o json --file docs/grype-python-3.10-slim.json
"$GRYPE" postgres:15-alpine                -o json --file docs/grype-postgres-15-alpine.json
"$GRYPE" redis:7-alpine                    -o json --file docs/grype-redis-7-alpine.json
"$GRYPE" quay.io/keycloak/keycloak:24.0    -o json --file docs/grype-keycloak-24.0.json
"$GRYPE" mher/flower:2.0                   -o json --file docs/grype-flower-2.0.json

# Licenses (must run in each venv to enumerate that venv's packages)
.venv/Scripts/python.exe         -m piplicenses --format=json --with-urls --output-file=docs/licenses-api.json
.venv-worker/Scripts/python.exe  -m piplicenses --format=json --with-urls --output-file=docs/licenses-worker.json
```
