# scripts/test_websocket.py
# WebSocket 실시간 수신 테스트
# 실행: python scripts/test_websocket.py {session_id}
# 세션 전송(test_full_flow.py)과 별도 터미널에서 동시에 실행

import asyncio
import json
import sys
import websockets

BASE_WS = "ws://localhost:8000/api/v1"


async def listen(session_id: int):
    url = f"{BASE_WS}/results/ws/sessions/{session_id}"
    print(f"WebSocket 연결 중: {url}")

    async with websockets.connect(url) as ws:
        print("✅ 연결됨. 분석 결과 대기 중...\n")
        async for raw in ws:
            msg = json.loads(raw)
            print(f"[수신] measured_at={msg.get('measured_at')}")
            print(f"       score={msg.get('predict', {}).get('score')}")
            features = msg.get("features", {})
            if features:
                hr = features.get("HR") or features.get("hr")
                sdnn = features.get("SDNN") or features.get("sdnn")
                print(f"       HR={hr}  SDNN={sdnn}")
            print()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("사용법: python scripts/test_websocket.py {session_id}")
        sys.exit(1)
    asyncio.run(listen(int(sys.argv[1])))
