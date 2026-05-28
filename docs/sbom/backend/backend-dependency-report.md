# 백엔드 SBOM 검증 보고서

## 범위

| 영역 | 기준 파일 | 산출물 | 컴포넌트 수 |
|---|---|---|---:|
| FastAPI | `caredio_backend/fast_api/requirements_py310.txt` | `backend-api-sbom.cdx.json` | 58 |
| Celery Worker | `caredio_backend/worker/requirements_py310.txt` | `backend-worker-sbom.cdx.json` | 55 |
| 백엔드 통합 | 위 두 requirements 파일 | `backend-combined-sbom.cdx.json` | 77 |

## 검증 내용

- 백엔드 SBOM은 `requirements_py310.txt`에 명시된 직접 의존성을 기준으로 작성했습니다.
- `boto3>=1.34.0` 같은 버전 범위는 실제 고정 버전이 아니므로 specifier 형태로 보존했습니다.
- lockfile 기반의 전이 의존성 전체 SBOM은 아닙니다. 운영 증적에서 전이 의존성까지 필요하면 동일 Python 버전의 가상환경에서 resolved SBOM을 별도로 생성해야 합니다.

## API/Worker 의존성 차이

- 공통 직접 의존성: 36개
- API 전용 직접 의존성: 22개
- Worker 전용 직접 의존성: 19개

### API 전용

`anyio`, `async-timeout`, `cffi`, `cryptography`, `dotenv`, `ecdsa`, `exceptiongroup`, `h11`, `httpcore`, `httpx`, `pyasn1`, `pycparser`, `pyjwt`, `pytest`, `python-jose`, `python-multipart`, `rsa`, `sniffio`, `starlette`, `tomli`, `uvicorn`, `websockets`

### Worker 전용

`catboost`, `charset-normalizer`, `contourpy`, `cycler`, `fonttools`, `joblib`, `kiwisolver`, `lightgbm`, `matplotlib`, `neurokit2`, `pandas`, `pillow`, `pyparsing`, `pytz`, `pywavelets`, `scikit-learn`, `scipy`, `threadpoolctl`, `urllib3`
