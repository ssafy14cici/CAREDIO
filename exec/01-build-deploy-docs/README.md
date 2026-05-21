# 01. 빌드 및 배포 문서

이 폴더는 GitLab 소스 clone 이후 빌드와 배포를 수행할 수 있도록 정리한 문서를 포함합니다. 소스 코드는 포함하지 않습니다.

## 문서 목록

- `빌드_및_배포_문서.md`
  - GitLab clone 이후 빌드/배포 절차
  - JVM, 웹서버, WAS/런타임, DB, Docker 이미지 버전
  - 환경변수 파일 구조
  - 배포 특이사항
  - DB 접속/ERD 관련 파일 목록

- `포팅_실행_매뉴얼.md`
  - 새 서버/WSL 설치 순서
  - Docker image load, env 설정, DNS/인증서, 검증 및 장애 대응

- `jenkins_pipeline.groovy`
  - Jenkins pipeline script 전문

## 작성 원칙

- 비밀번호, Access Key, Secret Key, 토큰 원문은 문서에 적지 않습니다.
- 실제 값이 필요한 항목은 env 파일명과 변수명으로 참조합니다.
