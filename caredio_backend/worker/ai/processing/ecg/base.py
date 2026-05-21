"""ECGDetector 추상 기반 클래스 + 구체 구현."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable

import numpy as np


class ECGDetector(ABC):
    """모든 R-peak 검출기가 구현해야 하는 인터페이스."""

    name: str                  # 레지스트리 키 / API 식별자
    is_numba: bool = False     # pre-warm 필요 여부

    @abstractmethod
    def detect(self, signal: np.ndarray, sampling_rate: int) -> np.ndarray:
        """R-peak 샘플 인덱스를 np.ndarray[int64] 로 반환."""
        ...

    def detect_safe(self, signal: np.ndarray, sampling_rate: int) -> np.ndarray:
        """예외를 잡아서 빈 배열로 폴백 — FastAPI 핸들러에서 안전하게 호출 가능."""
        try:
            peaks = self.detect(signal, sampling_rate)
            return np.asarray(peaks, dtype=np.int64)
        except Exception:
            return np.empty(0, dtype=np.int64)

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name!r})"


# ── 함수 포인터로 즉석 생성 ────────────────────────────────────

class FuncDetector(ECGDetector):
    """기존 callable 을 ECGDetector 로 감싸는 경량 어댑터."""

    def __init__(self, fn: Callable, name: str, is_numba: bool = False):
        self._fn   = fn
        self.name  = name
        self.is_numba = is_numba

    def detect(self, signal: np.ndarray, sampling_rate: int) -> np.ndarray:
        return self._fn(signal, sampling_rate)


# ── 구체 클래스 ───────────────────────────────────────────────

class NumbaPanTompkins(ECGDetector):
    name      = "numba_pantompkins"
    is_numba  = True

    def detect(self, signal: np.ndarray, sampling_rate: int) -> np.ndarray:
        from .algorithms.detectors import pantompkins_numba
        return pantompkins_numba(signal, sampling_rate)


class NumbaElgendi(ECGDetector):
    name      = "numba_elgendi"
    is_numba  = True

    def detect(self, signal: np.ndarray, sampling_rate: int) -> np.ndarray:
        from .algorithms.detectors import elgendi_numba
        return elgendi_numba(signal, sampling_rate)


class NK2Detector(ECGDetector):
    """NK2 method 이름 하나를 감싸는 범용 래퍼."""

    is_numba = False

    def __init__(self, method: str):
        self.name    = method
        self._method = method

    def detect(self, signal: np.ndarray, sampling_rate: int) -> np.ndarray:
        import neurokit2 as nk
        cleaned = nk.ecg_clean(signal, sampling_rate=sampling_rate, method=self._method)
        _, info = nk.ecg_peaks(cleaned, sampling_rate=sampling_rate, method=self._method)
        return np.asarray(info["ECG_R_Peaks"], dtype=np.int64)
