

'''
__init__.py 는 이 폴더가 python package로 인식시키기 위한 파일

비어 있어도 되지만, 아래와 같이 정의하면
from .tasks import analyze_sleep_chunk


from worker.tasks  import analyze_sleep_chunk 를
from worker import analyze_sleep_chunk
처럼 더 짧게 import할 수 있게 된다.
'''