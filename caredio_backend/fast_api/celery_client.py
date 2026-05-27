
# fastapi/celery_client.py


from celery import Celery
from packages.core.config import settings



# "tasks" Celery 인스턴스의 이름
celery_app = Celery(
    "tasks",
    broker=settings.CELERY_BROKER_URL
)



# 작업 요청 함수: tasks 파일 분리해서 설정하도록 추후 수정
analyze_segment = celery_app.signature("worker.tasks.analyze_segment")
finalize_analysis = celery_app.signature("worker.tasks.finalize_analysis")
complete_session = celery_app.signature("worker.tasks.complete_session")
terminate_session_by_timeout = celery_app.signature("worker.tasks.terminate_session_by_timeout")
mark_session_timeout = celery_app.signature("worker.tasks.mark_session_timeout")
send_sms = celery_app.signature("worker.tasks.send_sms")


