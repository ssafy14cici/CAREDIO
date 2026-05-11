# 다른 모듈에서 사용 예시:
#   from packages.core.hash_util import compute_sha256_from_bytes
#   hash_value = compute_sha256_from_bytes(b"some data")

import hashlib
from pathlib import Path
from typing import Union


# 청크 크기 = 64KB
# 
# 이 값의 의미:
#   대용량 파일을 읽을 때 한 번에 64KB씩만 메모리에 올림
#
# 주의: ECG 10초 데이터는 약 20KB라 청크 처리 안 해도 됨
#         이건 합본 파일이나 큰 파일을 위한 안전장치
CHUNK_SIZE = 64 * 1024  # 64KB


def compute_sha256_from_bytes(data: bytes) -> str:
    """
    Args:
        data: 해시 계산할 바이트 데이터
        
    Returns:
        16진수 SHA-256 해시 문자열 (소문자, 64자)
    """
    return hashlib.sha256(data).hexdigest()


def compute_sha256_from_file(file_path: Union[str, Path]) -> str:
    """
    파일의 SHA-256 해시를 청크 단위로 계산.
    
    Args:
        file_path: 파일 경로 (str 또는 Path 객체)
        
    Returns:
        16진수 SHA-256 해시 문자열
        
    Raises:
        FileNotFoundError: 파일이 존재하지 않을 때
    """
    file_path = Path(file_path)
    
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    # SHA-256 해시 객체 생성
    sha256 = hashlib.sha256()
    
    # 'rb' = read binary 모드
    with open(file_path, "rb") as f:
        # f.read(CHUNK_SIZE)의 결과를 chunk에 할당하면서 동시에 조건 검사
        # 빈 바이트(b"")가 반환되면 (= 파일 끝) 루프 종료
        while chunk := f.read(CHUNK_SIZE):
            sha256.update(chunk)
    
    # 최종 해시 문자열 반환
    return sha256.hexdigest()


def verify_hash_bytes(expected: str, data: bytes) -> bool:
    """
    바이트 데이터의 hash가 expected와 일치하는지 확인.
    
    Args:
        expected: 기대하는 해시 (보통 클라이언트가 전송한 값)
        data: 검증할 바이트 데이터
        
    Returns:
        True: 일치 / False: 불일치

    """
    actual = compute_sha256_from_bytes(data)

    return actual == expected


def verify_hash_file(expected: str, file_path: Union[str, Path]) -> bool:
    """
    파일의 hash가 expected와 일치하는지 확인.
    
    Args:
        expected: 기대하는 해시 (보통 DB에 저장된 값)
        file_path: 검증할 파일 경로
        
    Returns:
        True: 파일 무결성 OK / False: 변조됨
    """
    actual = compute_sha256_from_file(file_path)
    return actual == expected
