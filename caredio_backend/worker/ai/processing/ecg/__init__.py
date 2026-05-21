"""ecg — ECG R-peak 검출 + HRV 파이프라인 모듈.

빠른 시작::

    from worker.ai.processing.ecg.pipeline import ECGPipeline
    from worker.ai.processing.ecg.base import NK2Detector

    pipeline = ECGPipeline(detector=NK2Detector("neurokit"), cleanup="neurokit")
    result   = pipeline.run(signal, sampling_rate=250, compute_hrv=True)
    print(result.hrv["SDNN"])
"""
from .base     import ECGDetector, NumbaPanTompkins, NumbaElgendi, NK2Detector
from .pipeline import ECGPipeline, PipelineResult
from .cleanup  import fixpeaks_clean

__all__ = [
    "ECGDetector", "NumbaPanTompkins", "NumbaElgendi", "NK2Detector",
    "ECGPipeline", "PipelineResult",
    "fixpeaks_clean",
]
