
import os
import numpy as np
import structlog
import joblib
import time
from typing import List, Dict, Any, Optional


from packages.core.config import settings
from packages.core.audit.log_helper import celery_step
import packages.db.base


TASK_NAME = "worker.ai.main"



# ==================================================================================================
# from worker.ai.processing.preictal import extract_hrv_from_signal, analysis_from_hrv, run_preictal_analysis, extract_hrv_from_file,
# 모듈을 동적으로 로드: "worker.ai.processing.preictal"
import importlib
module_path = settings.MODULE_PATH
processor = importlib.import_module(module_path)




# ==================================================================================================
# extract_hrv

def extract_hrv_from_signal(
        signal: np.ndarray, recording_id: int, start_seq_no: int,
        request_id: str
) -> Dict:
    """
    :param signal:
    :param recording_id:
    :param start_seq_no:
    :return:

    called by tasks.analyze_segment
    """

    structlog.contextvars.bind_contextvars(
        request_id=request_id,
        recording_id=recording_id,
    )

    celery_step("extract_hrv_start", task_name=TASK_NAME, recording_id=recording_id, start_seq_no=start_seq_no)

    # -----------------------------------------------------------
    # 1. extract_hrv
    hrv_feature = None





    # 전처리 실패 확인 (치명적 오류)
    if hrv_feature is None:
        celery_step("extract_hrv_fail", task_name=TASK_NAME, level="error", recording_id=recording_id, start_seq_no=start_seq_no, reason="hrv_feature_is_none")
        return None

    # -----------------------------------------------------------
    # 2. 작업 완료 로깅
    celery_step("extract_hrv_complete", task_name=TASK_NAME, recording_id=recording_id, start_seq_no=start_seq_no)
    return hrv_feature




# --------------------------------------------------------------------------------------------------------------------
# predict

def predict_score(
        hrv_list: List[Dict],
        recording_id: int,
        start_hrv_id: int,
        request_id: str | None
) -> float:
    """
    :param hrv_list:
    :param recording_id:
    :param start_hrv_id:
    :param request_id:
    :return:

    called by tasks.def analyze_segment
    """

    structlog.contextvars.bind_contextvars(
        request_id=request_id,
        recording_id=recording_id,
    )

    celery_step("predict_score_start", task_name=TASK_NAME, recording_id=recording_id, start_hrv_id=start_hrv_id)

    # -----------------------------------------------------------
    # Predict score
    pred_score = None




    if pred_score is None:
        celery_step("predict_score_failed", task_name=TASK_NAME, level="error", recording_id=recording_id, start_hrv_id=start_hrv_id)
        return None    # 추론 실패


    # -----------------------------------------------------------
    # 작업 완료 로깅
    celery_step("predict_score_success", task_name=TASK_NAME, recording_id=recording_id, start_hrv_id=start_hrv_id, pred_score=pred_score)
    return pred_score



