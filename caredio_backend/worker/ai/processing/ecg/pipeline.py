"""ECGPipeline — detect → clean → HRV 를 하나의 객체로 묶음.

사용 예::

    pipeline = ECGPipeline(detector=NumbaPanTompkins(), cleanup="neurokit")
    result   = pipeline.run(signal, sampling_rate=250, compute_hrv=True)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .base import ECGDetector
from .cleanup import fixpeaks_clean


@dataclass
class PipelineResult:
    """pipeline.run() 반환값. dict 변환도 지원."""

    peaks_raw:     list[int]
    peaks_cleaned: list[int]
    n_raw:         int
    n_cleaned:     int
    sampling_rate: int
    detector:      str
    cleanup:       str
    hrv:           dict[str, Any] = field(default_factory=dict)
    error:         str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "peaks_raw":     self.peaks_raw,
            "peaks_cleaned": self.peaks_cleaned,
            "n_raw":         self.n_raw,
            "n_cleaned":     self.n_cleaned,
            "sampling_rate": self.sampling_rate,
            "detector":      self.detector,
            "cleanup":       self.cleanup,
            "hrv":           self.hrv,
            "error":         self.error,
        }


class ECGPipeline:
    """단일 ECGDetector + cleanup method + HRV 계산을 순서대로 실행.

    Parameters
    ----------
    detector : ECGDetector 구현체
    cleanup  : 'neurokit' (정확도용) | 'kubios' (HRV용) | None (cleanup 생략)
    hrv_features : HRV 출력에 포함할 feature_map 키 목록. None 이면 전체.
    """

    def __init__(
        self,
        detector: ECGDetector,
        cleanup: str | None = "neurokit",
        hrv_features: list[str] | None = None,
    ):
        self.detector     = detector
        self.cleanup      = cleanup
        self.hrv_features = hrv_features

    # ── 공개 API ─────────────────────────────────────────────

    def run(
        self,
        signal: np.ndarray,
        sampling_rate: int,
        *,
        compute_hrv: bool = True,
    ) -> PipelineResult:
        """전체 파이프라인 실행.

        Parameters
        ----------
        signal        : 1-D ECG 신호 (float64)
        sampling_rate : 샘플링 주파수 (Hz)
        compute_hrv   : True 이면 HRV 17 지표 계산 (peaks >= 10 필요)
        """
        error = ""

        # 1. R-peak 검출
        peaks_raw = self.detector.detect_safe(signal, sampling_rate)

        # 2. RR cleanup
        if self.cleanup and len(peaks_raw) >= 4:
            peaks_cleaned = fixpeaks_clean(peaks_raw, sampling_rate, self.cleanup)
        else:
            peaks_cleaned = peaks_raw.copy()

        # 3. HRV 계산
        hrv: dict[str, Any] = {}
        if compute_hrv:
            hrv, error = self._compute_hrv(peaks_cleaned, sampling_rate)

        return PipelineResult(
            peaks_raw     = peaks_raw.tolist(),
            peaks_cleaned = peaks_cleaned.tolist(),
            n_raw         = len(peaks_raw),
            n_cleaned     = len(peaks_cleaned),
            sampling_rate = sampling_rate,
            detector      = self.detector.name,
            cleanup       = self.cleanup or "none",
            hrv           = hrv,
            error         = error,
        )

    # ── 내부 ─────────────────────────────────────────────────

    _FEATURE_MAP: dict[str, str] = {
        "MeanNN": "HRV_MeanNN",
        "SDNN":   "HRV_SDNN",
        "RMSSD":  "HRV_RMSSD",
        "pNN20":  "HRV_pNN20",
        "pNN50":  "HRV_pNN50",
        "LF":     "HRV_LF",
        "HF":     "HRV_HF",
        "LFHF":   "HRV_LFHF",
        "SD1":    "HRV_SD1",
        "SD2":    "HRV_SD2",
        "SD1SD2": "HRV_SD1SD2",
        "ApEn":   "HRV_ApEn",
        "SampEn": "HRV_SampEn",
        "DFA1":   "HRV_DFA_alpha1",
        "DFA2":   "HRV_DFA_alpha2",
        "CorrDim":"HRV_CD",
        "MSE":    "HRV_MSEn",
    }

    def _compute_hrv(
        self,
        peaks: np.ndarray,
        sampling_rate: int,
    ) -> tuple[dict[str, Any], str]:
        import warnings
        import neurokit2 as nk

        if len(peaks) < 10:
            return {}, f"peaks too few for HRV ({len(peaks)} < 10)"

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                hrv_df = nk.hrv(peaks, sampling_rate=sampling_rate, show=False)
        except Exception as exc:
            return {}, str(exc)

        keys = self.hrv_features or list(self._FEATURE_MAP.keys())
        result: dict[str, Any] = {}
        for short in keys:
            col = self._FEATURE_MAP.get(short)
            if col and col in hrv_df.columns:
                val = hrv_df[col].iloc[0]
                value = float(val)
                result[short] = value if np.isfinite(value) else None

        return result, ""
