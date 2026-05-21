# OceansBio 포팅 제출 자료

이 폴더는 포팅 제출용 자료만 포함합니다. 소스 코드는 별도 업로드하지 않습니다.

서버 운영 파일과 설치 스크립트, Docker image tar 파일은 Google Drive 포팅 패키지에 별도로 포함되어 있습니다.

- https://drive.google.com/drive/folders/1xtMhx5jPX7iMqdqFix7-zp1JAtk8rgI9?usp=sharing

## 제출 구조

- `01-build-deploy-docs/`
  - GitLab 소스 clone 이후 빌드 및 배포할 수 있도록 정리한 문서
  - JVM, 웹서버, WAS, DB, Docker 이미지 버전과 환경변수 파일 구조
  - Jenkins pipeline script

- `02-external-service-information/`
  - 프로젝트에서 사용하는 외부 서비스 정보
  - 외부 계정, 발급 정보, webhook, registry/package repository 접근 정보

- `03-db-dump/`
  - DB dump 파일 최신본

- `04-scenario/`
  - 시연 순서에 따른 site 화면별, 실행별 상세 설명

## 작성 원칙

- 비밀번호, Access Key, Secret Key, 토큰 원문은 문서에 적지 않습니다.
- 실제 값이 필요한 항목은 env 파일명, 변수명, credential ID로만 참조합니다.
