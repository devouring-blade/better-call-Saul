"""Test không gọi LLM thật."""
import os
import socket
import threading

import pytest

os.environ["ANTHROPIC_API_KEY"] = ""


@pytest.fixture
def claude_im_lang(monkeypatch):
    """Máy chủ giả ở localhost thay cho API Anthropic: nhận yêu cầu rồi không bao giờ trả lời, như khi rớt mạng giữa
    chừng. Trả hàm chạy(viec, giay): kết quả của viec(), hoặc báo hỏng nếu quá `giay` giây chưa xong."""
    may_chu = socket.create_server(("127.0.0.1", 0))
    for bien in ("ANTHROPIC_BASE_URL", "ANTHROPIC_API_URL"):
        monkeypatch.setenv(bien, f"http://127.0.0.1:{may_chu.getsockname()[1]}")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "khoa-gia")

    def chay(viec, giay=20):
        ket_qua = []
        luong = threading.Thread(target=lambda: ket_qua.append(viec()), daemon=True)
        luong.start()
        luong.join(giay)
        assert ket_qua, f"sau {giay} giây vẫn chờ"
        return ket_qua[0]
    yield chay
    may_chu.close()
