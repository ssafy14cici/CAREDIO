class IntegrityError(Exception):
    """무결성 검증 관련 기본 예외입니다."""


class FileNotFoundIntegrityError(IntegrityError):
    """무결성 검증 대상 파일을 찾을 수 없을 때 사용하는 예외입니다."""


class StorageTypeError(IntegrityError):
    """지원하지 않는 storage_type일 때 사용하는 예외입니다."""
