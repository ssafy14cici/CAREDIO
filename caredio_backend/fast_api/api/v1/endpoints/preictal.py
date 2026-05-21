# fast_api/api/v1/endpoints/preictal.py

import os
import json
# import numpy as np
import shutil
import structlog
# import uuid
from datetime import datetime, date, timedelta, timezone
from pathlib import Path as FilePath
from typing import Dict, Any, Optional, List


from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, Path, Query, Body, Header
from starlette import status
from sqlalchemy.orm import Session


# from server.packages.core.config import settings
# from packages.core.config import settings
# from packages.db.session import get_db
# from packages.core.audit_log import write_audit_log # 공통 함수 불러오기



# from packages.db.session import get_audit_db
# from packages.db.models.enum import JobStatusEnum



# from packages.db.crud.subject import get_or_create_subject
# from packages.db.crud.preictal import create_recording, get_recording_by_id, update_recording, \
#     get_hrvs_by_recording_id, get_predicts_by_recording_id
# from packages.schemas.preictal import RecordingCreate, RecordingResponse, RecordingStopResponse, \
#     ResultRequest, ResultResponse, \
#     SegmentCreate, SegmentResult, SegmentResponse, ChunkResponse    # ChunkCreate



# 모듈을 동적으로 로드: "worker.ai.processing.preictal"
# import importlib
# module_path = settings.MODULE_PATH
# processor = importlib.import_module(module_path)



# Celery 호출용
# from fast_api.celery_client import analyze_segment, finalize_analysis


# Logger
log = structlog.get_logger("preictal")
router = APIRouter()



# -------------------------------------------------------------------------------------
# jwt 인증용
# from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
# import jwt                                          # pip install PyJWT
# from jwt import PyJWKClient
# import hashlib
# import requests


# 1. Keycloak에서 실시간으로 공개키(인감 복사본) 가져오기 (실무에서는 서버 시작할 때 한 번만 가져와서 메모리에 저장해둡니다)




# -------------------------------------------------------------------------------------

