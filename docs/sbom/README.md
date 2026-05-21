# SBOM 디렉터리

이 디렉터리는 Caredio/OceansBio 프로젝트의 SBOM 증적을 보관합니다.

- `SBOM_INDEX.md`: 현재 산출물 목록과 검증 메모
- `generation-guide.md`: SBOM 재생성 절차
- `backend/`: 백엔드 API/Worker Python requirements SBOM
- `containers/`: 현재 Docker 이미지별 Syft CycloneDX SBOM과 과거 보관본
- `frontend/`: Flutter 클라이언트 SBOM과 취약점 점검 결과
- `infra/`: Docker Compose 수준 인프라 SBOM

현재 기준: Compose 이미지 17개, 현재 컨테이너 SBOM 17개, 백엔드 SBOM 3개, 프론트엔드 SBOM 1개, 인프라 SBOM 1개입니다.
