"""Khởi động ứng dụng chat của agent luật sư, http://127.0.0.1:8002."""
import threading

import uvicorn

from agent.web.app import app
from retrieval import pipeline

if __name__ == "__main__":
    threading.Thread(target=lambda: pipeline.bo_tim().tim("khởi động"), daemon=True).start()  # nạp chỉ mục, model
    uvicorn.run(app, host="127.0.0.1", port=8002)
