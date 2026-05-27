# SBOM 재생성 가이드

## 1. 백엔드 SBOM

백엔드 SBOM은 `requirements_py310.txt`에 명시된 직접 의존성을 기준으로 생성합니다.

```powershell
python C:\Users\SSAFY\Documents\Codex\2026-05-17\ssh-host-ec2\refresh_local_sbom.py
python C:\Users\SSAFY\Documents\Codex\2026-05-17\ssh-host-ec2\rewrite_sbom_docs_ko.py
```

산출물:

- `docs/SBOM/backend/backend-api-sbom.cdx.json`
- `docs/SBOM/backend/backend-worker-sbom.cdx.json`
- `docs/SBOM/backend/backend-combined-sbom.cdx.json`
- `docs/SBOM/backend/backend-dependency-report.md`

## 2. 인프라 Compose SBOM

서버의 Compose 설정을 기준으로 생성합니다. env 값은 포함하지 않습니다.

```powershell
ssh -i C:\Users\SSAFY\.ssh\K14S304T.pem ubuntu@k14s304.p.ssafy.io "python3 /home/ubuntu/generate-infra-sbom.py /home/ubuntu/oceansbio"
scp -i C:\Users\SSAFY\.ssh\K14S304T.pem ubuntu@k14s304.p.ssafy.io:/home/ubuntu/oceansbio/docs/sbom/INFRA_SBOM_CURRENT.md docs/SBOM/infra/INFRA_SBOM.md
scp -i C:\Users\SSAFY\.ssh\K14S304T.pem ubuntu@k14s304.p.ssafy.io:/home/ubuntu/oceansbio/docs/sbom/infra-compose-sbom.cdx.json docs/SBOM/infra/infra-compose-sbom.cdx.json
```

## 3. 컨테이너 이미지 SBOM

Docker Desktop이 실행 중이고 현재 이미지가 로컬 Docker에 로드되어 있어야 합니다.

```powershell
cd C:\free\S14P31S304
$images = Get-Content docs\SBOM\infra-images.txt
foreach ($image in $images) {
  $file = ($image -replace '[/:]', '_') + '.cdx.json'
  syft "docker:$image" -o "cyclonedx-json=docs\SBOM\containers\$file"
}
syft version | Out-File docs\SBOM\syft-version.txt -Encoding utf8
```

## 4. JSON 검증

```powershell
python -m json.tool docs\SBOM\backend\backend-api-sbom.cdx.json > $null
python -m json.tool docs\SBOM\backend\backend-worker-sbom.cdx.json > $null
python -m json.tool docs\SBOM\backend\backend-combined-sbom.cdx.json > $null
python -m json.tool docs\SBOM\infra\infra-compose-sbom.cdx.json > $null
Get-ChildItem docs\SBOM\containers -Filter *.cdx.json | ForEach-Object {
  python -m json.tool $_.FullName > $null
}
```
