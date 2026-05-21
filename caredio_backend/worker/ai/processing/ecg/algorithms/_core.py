"""Numba JIT primitives — bandpass, MWA, PT/Elgendi detection, peak refinement.

이 파일의 함수들은 @njit(cache=True) 로 컴파일되어 호출 시 자동 캐시됩니다.
첫 호출(cold start) 시 ~3–5초 컴파일 지연이 있으며, ecg/api/lifespan.py 의
prewarm() 이 서버 기동 시점에 미리 처리합니다.
"""
import numpy as np
import numba as nb
from scipy.signal import butter, lfilter


# ── 공통 유틸 ─────────────────────────────────────────────────

def bandpass(signal: np.ndarray, lowcut: float, highcut: float,
             sampling_rate: int, order: int = 1) -> np.ndarray:
    nyq = 0.5 * sampling_rate
    b, a = butter(order, [lowcut / nyq, highcut / nyq], btype="band")
    return lfilter(b, a, signal)


@nb.njit(cache=True)
def mwa(signal: np.ndarray, window_size: int) -> np.ndarray:
    """이동 평균 (causal). 초기 구간은 실제 샘플 수로 나눔."""
    n = len(signal)
    out = np.empty(n)
    cumsum = 0.0
    for i in range(n):
        cumsum += signal[i]
        if i < window_size:
            out[i] = cumsum / (i + 1)
        else:
            cumsum -= signal[i - window_size]
            out[i] = cumsum / window_size
    return out


@nb.njit(cache=True)
def refine_to_raw_peak(raw: np.ndarray, detected: np.ndarray,
                        window: int) -> np.ndarray:
    """각 검출 피크를 raw 신호의 ±window 샘플 내 local extremum 으로 스냅.
    |raw - local_mean| argmax 방식이라 R-peak 극성에 무관."""
    n = len(raw)
    out = np.empty(len(detected), dtype=np.int64)
    for k in range(len(detected)):
        p = detected[k]
        s = max(0, p - window)
        e = min(n, p + window + 1)
        mean_val = 0.0
        for i in range(s, e):
            mean_val += raw[i]
        mean_val /= (e - s)
        best_idx = s
        best_dev = abs(raw[s] - mean_val)
        for i in range(s + 1, e):
            dev = abs(raw[i] - mean_val)
            if dev > best_dev:
                best_dev = dev
                best_idx = i
        out[k] = best_idx
    return out


# ── Pan-Tompkins 핵심 검출 루프 ──────────────────────────────

@nb.njit(cache=True)
def pantompkins_detect(squared: np.ndarray, sampling_rate: int) -> np.ndarray:
    """MWA 적용 후 adaptive threshold (SPKI/NPKI) 기반 피크 검출.
    missed-beat 검색 포함 (1.66× RR 초과 시 재탐색)."""
    N = int(0.12 * sampling_rate)
    smoothed = mwa(squared, N)

    blank = int(0.2 * sampling_rate)
    for i in range(min(blank, len(smoothed))):
        smoothed[i] = 0.0

    min_dist = int(0.3 * sampling_rate)
    min_missed_dist = int(0.25 * sampling_rate)

    SPKI = 0.0
    NPKI = 0.0
    signal_peaks = [np.int64(0)] * 0
    all_peaks = [np.int64(0)] * 0
    last_peak = -min_dist
    last_all_idx = -1

    for i in range(1, len(smoothed) - 1):
        if smoothed[i] > smoothed[i - 1] and smoothed[i] > smoothed[i + 1]:
            if smoothed[i] == smoothed[i - 1] or smoothed[i] == smoothed[i + 1]:
                continue
            all_peaks.append(np.int64(i))
            peak_val = smoothed[i]
            threshold = NPKI + 0.25 * (SPKI - NPKI)

            if peak_val > threshold and i > last_peak + min_dist:
                if len(signal_peaks) > 9:
                    rr_ave = (signal_peaks[-1] - signal_peaks[-9]) // 8
                    if i - last_peak > int(1.66 * rr_ave):
                        threshold2 = 0.5 * threshold
                        best_missed = np.int64(-1)
                        best_val = -1.0
                        for j in range(last_all_idx + 1, len(all_peaks) - 1):
                            mp = all_peaks[j]
                            if (mp > last_peak + min_missed_dist
                                    and mp < i - min_missed_dist
                                    and smoothed[mp] > threshold2):
                                if smoothed[mp] > best_val:
                                    best_val = smoothed[mp]
                                    best_missed = np.int64(mp)
                        if best_missed >= 0:
                            signal_peaks.append(best_missed)

                signal_peaks.append(np.int64(i))
                last_peak = i
                last_all_idx = len(all_peaks) - 1
                SPKI = 0.125 * peak_val + 0.875 * SPKI
            else:
                NPKI = 0.125 * peak_val + 0.875 * NPKI

    signal_peaks.sort()
    return np.array(signal_peaks)


# ── Elgendi 핵심 검출 루프 ────────────────────────────────────

@nb.njit(cache=True)
def elgendi_detect(signal_abs: np.ndarray, sampling_rate: int) -> np.ndarray:
    """Two-MWA 기반 QRS 블록 검출. stateless → streaming에서도 안정."""
    w1 = int(0.12 * sampling_rate)   # QRS 창
    w2 = int(0.60 * sampling_rate)   # beat 창
    mwa_qrs  = mwa(signal_abs, w1)
    mwa_beat = mwa(signal_abs, w2)

    qrs_dur  = int(0.08 * sampling_rate)
    rr_dist  = int(0.30 * sampling_rate)

    QRS = [np.int64(0)] * 0
    in_block = False
    start = 0

    for i in range(len(mwa_qrs)):
        if not in_block and mwa_qrs[i] > mwa_beat[i]:
            in_block = True
            start = i
        elif in_block and mwa_qrs[i] <= mwa_beat[i]:
            in_block = False
            end = i - 1
            if end - start > qrs_dur:
                best_idx = start
                best_val = signal_abs[start]
                for j in range(start + 1, end + 1):
                    if signal_abs[j] > best_val:
                        best_val = signal_abs[j]
                        best_idx = j
                if len(QRS) == 0 or best_idx - QRS[-1] > rr_dist:
                    QRS.append(np.int64(best_idx))

    return np.array(QRS)
