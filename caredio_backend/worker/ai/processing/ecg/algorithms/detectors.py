"""Batch R-peak detector functions — Numba 2종 + NK2 5종.

모든 함수는 (signal: np.ndarray, sampling_rate: int) → np.ndarray[int64] 시그니처.
"""
import numpy as np
import neurokit2 as nk

from ._core import bandpass, pantompkins_detect, elgendi_detect, refine_to_raw_peak


# ── Numba 구현 ────────────────────────────────────────────────

def pantompkins_numba(signal: np.ndarray, sampling_rate: int) -> np.ndarray:
    signal = np.ascontiguousarray(signal, dtype=np.float64)
    cleaned = bandpass(signal, 5, 15, sampling_rate, order=1)
    diff = np.diff(cleaned)
    peaks = pantompkins_detect(diff * diff, sampling_rate)
    return refine_to_raw_peak(signal, peaks, int(0.1 * sampling_rate))


def elgendi_numba(signal: np.ndarray, sampling_rate: int) -> np.ndarray:
    signal = np.ascontiguousarray(signal, dtype=np.float64)
    cleaned = bandpass(signal, 8, 20, sampling_rate, order=2)
    peaks = elgendi_detect(np.abs(cleaned), sampling_rate)
    return refine_to_raw_peak(signal, peaks, int(0.1 * sampling_rate))


# ── NK2 래퍼 팩토리 ───────────────────────────────────────────

def _make_nk2_detector(method: str):
    """NK2 method 이름으로 detector 함수를 생성하는 팩토리."""
    def detect(signal: np.ndarray, sampling_rate: int) -> np.ndarray:
        cleaned = nk.ecg_clean(signal, sampling_rate=sampling_rate, method=method)
        _, info = nk.ecg_peaks(cleaned, sampling_rate=sampling_rate, method=method)
        return np.asarray(info["ECG_R_Peaks"], dtype=np.int64)
    detect.__name__ = method
    return detect


neurokit          = _make_nk2_detector("neurokit")
pantompkins1985   = _make_nk2_detector("pantompkins1985")
hamilton2002      = _make_nk2_detector("hamilton2002")
elgendi2010       = _make_nk2_detector("elgendi2010")
engzeemod2012     = _make_nk2_detector("engzeemod2012")


# ── pre-warm helper (Numba cold-start 제거) ───────────────────

def prewarm(fs: int = 250) -> None:
    """더미 신호로 Numba JIT 함수를 미리 컴파일한다."""
    dummy = np.random.default_rng(0).standard_normal(int(10 * fs))
    pantompkins_numba(dummy, fs)
    elgendi_numba(dummy, fs)
