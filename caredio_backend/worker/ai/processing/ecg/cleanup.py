"""fixpeaks_clean — NK2 버전 차이를 흡수하는 래퍼.

method 선택 지침:
  'neurokit' — R-peak 정확도 평가용. RR이 명백히 비정상인 구간만 보정.
               ectopic (PVC/PAC) 을 삭제하지 않으므로 MIT-BIH GT 기준 평가에 적합.
  'kubios'   — HRV 지표 계산용. ectopic beat 를 의도적으로 제거해 sinus-only RR 생성.
               sub-007 같은 장시간 HRV 분석에 적합.
"""
from __future__ import annotations

import numpy as np


def fixpeaks_clean(
    peaks: np.ndarray,
    sampling_rate: int,
    method: str = "neurokit",
) -> np.ndarray:
    """signal_fixpeaks 의 NK2 버전 차이를 흡수해 cleaned peaks 배열만 반환.

    Parameters
    ----------
    peaks        : 정수 인덱스 배열 (R-peak 위치)
    sampling_rate: 샘플링 주파수 (Hz)
    method       : 'neurokit' | 'kubios'

    Returns
    -------
    np.ndarray[int64] — 정제된 R-peak 인덱스. 실패 시 원본 반환.
    """
    import neurokit2 as nk

    peaks = np.asarray(peaks, dtype=np.int64)
    if len(peaks) < 4:          # fixpeaks 최소 입력 조건
        return peaks

    try:
        out = nk.signal_fixpeaks(peaks, sampling_rate=sampling_rate,
                                  iterative=True, method=method)
        # NK2 버전마다 반환 타입이 다름
        if isinstance(out, tuple):
            # (artifacts_dict, peaks_clean) 또는 (peaks_clean, info)
            for item in out:
                if isinstance(item, (np.ndarray, list)) and len(item) > 0:
                    return np.asarray(item, dtype=np.int64)
            return peaks
        return np.asarray(out, dtype=np.int64)
    except Exception:
        return peaks
