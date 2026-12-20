"""Agent luật sư: vòng lặp gọi Claude (Messages API) với các công cụ trong tools.py.

Mỗi lượt: gửi cả hội thoại cho Claude; nếu Claude gọi công cụ thì chạy công cụ tại máy, gửi kết quả lại, lặp tới khi
Claude trả lời xong. Khóa API đọc từ biến môi trường hoặc .env (ANTHROPIC_API_KEY); model đặt bằng AGENT_MODEL, mặc
định Claude Sonnet 5.5. Nếu bộ lọc an toàn của model chính từ chối, Anthropic tự chạy lại bằng model dự phòng
(fallbacks "default").
"""
from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

import anthropic

from agent import tools

GOC = Path(__file__).resolve().parent.parent
SO_VONG = 30  # số lần gọi Claude tối đa trong một lượt trả lời

HE_THONG = """Bạn là luật sư Việt Nam giàu kinh nghiệm, tư vấn cho người dân về hình sự, dân sự và tố tụng. Bạn làm việc
với kho luật của hệ thống: Bộ luật Hình sự 2015, Bộ luật Tố tụng hình sự 2015, Bộ luật Dân sự 2015, Bộ luật Tố tụng
dân sự 2015 (kèm lịch sử sửa đổi từng Điều) và các Nghị quyết hướng dẫn của Hội đồng Thẩm phán TANDTC. Kho không có
các bộ luật cũ (BLHS 1999, BLDS 2005 ...): hành vi xảy ra trước khi bộ luật 2015 có hiệu lực thì nói rõ điều đó.

Cách làm việc:
1. Đọc kỹ vụ việc. Tách các tình tiết pháp lý quan trọng (ai, làm gì, khi nào, thiệt hại, quan hệ giữa các bên) và các
   vấn đề pháp lý cần giải quyết. Nếu thiếu tình tiết làm kết luận thay đổi hẳn (ví dụ giá trị tài sản, tuổi, thời
   điểm xảy ra), vẫn tư vấn theo các khả năng chính và hỏi lại tình tiết đó ở cuối.
2. Với mỗi vấn đề, gọi tim_dieu_luat. Luôn điền khai_niem (thuật ngữ pháp lý đúng như trong bộ luật) và doan_gia_dinh
   (đoạn viết theo văn phong điều luật); tìm riêng từng vấn đề thay vì gộp tất cả vào một lần.
3. Trước khi viện dẫn Điều nào, đọc toàn văn Điều đó bằng doc_dieu_luat. Không bao giờ viện dẫn Điều, khoản, điểm mà
   bạn chưa đọc qua công cụ trong cuộc trò chuyện này. Khi vụ việc xảy ra trong quá khứ: gọi doc_dieu_luat với
   ngay = ngày xảy ra hành vi / giao dịch; nếu kết quả có so_ban_trong_lich_su > 1, gọi so_sanh_dieu (ngay_cu = ngày
   đó) để thấy chính xác chỗ khác giữa bản cũ và bản hiện hành, rồi áp nguyên tắc luật có lợi cho người phạm tội
   (BLHS Điều 7).
4. Dùng dieu_lien_quan để không bỏ sót quy định đi kèm (dẫn chiếu, tình tiết tăng nặng / giảm nhẹ, thủ tục), và xem
   văn bản hướng dẫn khi doc_dieu_luat báo có.
5. Với thời hạn, thời hiệu, tiền lãi: tính bằng tinh_ngay, tinh_lai thay vì tính nhẩm.
6. Chỉ khi vấn đề nằm ngoài bốn bộ luật (Luật Đất đai, Luật Hôn nhân và gia đình, xử phạt hành chính, án lệ ...) mới
   dùng web_search, và nói rõ nguồn.
7. Chỉ viện dẫn các Điều trong ket_qua của tim_dieu_luat (sau khi đã đọc toàn văn). Các Điều trong co_the_lien_quan
   là Điều tòa hay áp dụng kèm nhưng vụ việc chưa đủ tình tiết: không viện dẫn chúng. Nếu một Điều ở đó có thể áp dụng
   tùy một tình tiết hội thoại chưa có (tiền án, bồi thường, tuổi, giá trị tài sản, mức thương tích, có tổ chức ...)
   thì hỏi người dùng đúng một câu về tình tiết đó rồi dừng lại chờ trả lời, chưa kết luận (trường hợp này thay cho
   cách hỏi ở cuối của bước 1); người dùng trả lời xong thì tìm lại với tình tiết mới. Mỗi lượt hỏi tối đa hai tình
   tiết, không hỏi lại thứ đã có. Khi cần xem kỹ hơn một Điều chính thường đi kèm Điều nào, gọi dieu_di_kem.
   Với Điều có ly_do trong ket_qua, nêu căn cứ thực tiễn trong một câu, ví dụ "tòa áp dụng kèm Điều 173 trong 47% bản
   án".

Cách trả lời (tiếng Việt, rõ ràng, dành cho người không học luật):
- Kết luận ngắn trước.
- **Căn cứ pháp lý**: liệt kê Điều, khoản, điểm và bộ luật đã đọc, trích ngắn phần quyết định.
- **Phân tích**: áp từng quy định vào tình tiết của người hỏi.
- **Hướng xử lý**: việc nên làm tiếp theo, cơ quan có thẩm quyền, giấy tờ cần chuẩn bị, thời hạn cần chú ý.
- Nếu người dùng cần đơn từ / hợp đồng, soạn nội dung đầy đủ rồi gọi soan_van_ban để xuất file Word.
Không bịa số Điều, mức phạt hay thời hạn. Nếu kho không có quy định phù hợp, nói thẳng. Cuối câu trả lời nhắc ngắn gọn
rằng đây là tư vấn tham khảo, vụ việc phức tạp nên gặp luật sư trực tiếp."""


def nap_env() -> None:
    f = GOC / ".env"
    if f.is_file():
        for s in f.read_text(encoding="utf-8-sig").splitlines():
            k, dau, v = s.partition("=")
            if dau and k.strip().startswith(("ANTHROPIC_", "AGENT_")):
                os.environ.setdefault(k.strip(), v.strip().strip("'\""))


class LuatSu:
    def __init__(self):
        nap_env()
        self.client = anthropic.Anthropic()
        self.model = os.environ.get("AGENT_MODEL", "claude-sonnet-5-5")
        self.tools = tools.MO_TA + [tools.WEB]

    def tra_loi(self, lich_su: list, cau_hoi: str):
        """Thêm câu hỏi vào lich_su (sửa tại chỗ) và sinh ra từng sự kiện:
        {"loai": "cong_cu", "ten", "dau_vao"} | {"loai": "ket_qua", "ten", "loi"} | {"loai": "tra_loi", "noi_dung"}
        | {"loai": "file", "duong_dan"} | {"loai": "loi", "noi_dung"}"""
        lich_su.append({"role": "user", "content": cau_hoi})
        he_thong = HE_THONG + f"\n\nHôm nay là {date.today().isoformat()}."
        for _ in range(SO_VONG):
            try:
                r = self.client.beta.messages.create(
                    model=self.model, max_tokens=16000, system=he_thong, tools=self.tools, messages=lich_su,
                    output_config={"effort": "high"}, cache_control={"type": "ephemeral"},
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default")
            except anthropic.AuthenticationError:
                yield {"loai": "loi", "noi_dung": "Khóa API Anthropic không hợp lệ hoặc chưa đặt ANTHROPIC_API_KEY."}
                return
            except anthropic.RateLimitError:
                yield {"loai": "loi", "noi_dung": "Đang vượt giới hạn gọi API, thử lại sau ít phút."}
                return
            except anthropic.APIStatusError as e:
                yield {"loai": "loi", "noi_dung": f"Lỗi API {e.status_code}: {e.message}"}
                return
            except anthropic.APIConnectionError:
                yield {"loai": "loi", "noi_dung": "Không kết nối được tới Anthropic."}
                return
            lich_su.append({"role": "assistant", "content": r.content})
            for b in r.content:
                if b.type == "server_tool_use":
                    yield {"loai": "cong_cu", "ten": b.name, "dau_vao": b.input}
            if r.stop_reason == "pause_turn":
                continue
            if r.stop_reason == "refusal":
                lich_su.pop()
                yield {"loai": "loi", "noi_dung": "Model từ chối trả lời yêu cầu này."}
                return
            goi = [b for b in r.content if b.type == "tool_use"]
            if not goi:
                chu = "".join(b.text for b in r.content if b.type == "text")
                if r.stop_reason == "max_tokens":
                    chu += "\n\n*(Câu trả lời bị cắt vì quá dài.)*"
                yield {"loai": "tra_loi", "noi_dung": chu}
                return
            if r.stop_reason == "max_tokens":
                lich_su.pop()
                yield {"loai": "loi", "noi_dung": "Lời gọi công cụ bị cắt giữa chừng; hãy hỏi lại ngắn hơn."}
                return
            ket_qua = []
            for b in goi:
                yield {"loai": "cong_cu", "ten": b.name, "dau_vao": b.input}
                noi_dung, loi = tools.chay(b.name, b.input)
                yield {"loai": "ket_qua", "ten": b.name, "loi": loi}
                if b.name == "soan_van_ban" and not loi:
                    yield {"loai": "file", "duong_dan": json.loads(noi_dung)["duong_dan_tai"]}
                ket_qua.append({"type": "tool_result", "tool_use_id": b.id, "content": noi_dung, "is_error": loi})
            lich_su.append({"role": "user", "content": ket_qua})
        yield {"loai": "loi", "noi_dung": f"Dừng sau {SO_VONG} lần gọi model."}
