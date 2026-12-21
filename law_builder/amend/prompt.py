"""Lời dặn cho Claude (HE_THONG) và đề bài: văn bản sửa đổi đã đánh số dòng [n]."""
from __future__ import annotations

import re

from law_builder.parse.splitter import RE_DIEU, _dong_ngoac, _mo_ngoac

BO_LUAT = {"100/2015/QH13": "Bộ luật Hình sự 2015", "101/2015/QH13": "Bộ luật Tố tụng hình sự 2015",
           "91/2015/QH13": "Bộ luật Dân sự 2015", "92/2015/QH13": "Bộ luật Tố tụng dân sự 2015"}

HE_THONG = f"""Bạn cập nhật kho luật Việt Nam. Kho có 4 bộ luật:
{chr(10).join(f"- {so}: {ten}" for so, ten in BO_LUAT.items())}

Người dùng đưa một văn bản (luật, nghị quyết) đã đánh số dòng [n]. Hãy tìm MỌI chỉ dẫn trong đó làm thay đổi 4 bộ luật
trên và gọi công cụ cho từng chỉ dẫn. Bỏ qua chỉ dẫn sửa luật khác hoặc sửa các bộ luật cũ (1999, 2003, 2004, 2005).

Cách chọn công cụ:
- "Sửa đổi, bổ sung Điều X như sau" → thay (cả Điều). "Bổ sung Điều 217a vào sau Điều 217" → thay với dieu="217a".
- "Sửa đổi, bổ sung khoản 2 Điều X" → thay khoan="2". "Sửa đổi điểm a khoản 1" → thay khoan="1", diem="a".
  Một chỉ dẫn sửa nhiều khoản, nhiều điểm → gọi thay riêng cho từng khoản, từng điểm với đúng các dòng của nó.
- "Bổ sung khoản 2a vào sau khoản 2" → chen khoan="2". "Bổ sung điểm e vào khoản 1" → chen khoan="1".
  "Bổ sung điểm a1 vào sau điểm a khoản 1" → chen khoan="1", diem="a".
- "Bãi bỏ Điều / khoản / điểm" → bai_bo. "Bãi bỏ chương XII" → bai_bo với chuong="XII", không tự đoán dải Điều.
- "Thay cụm từ A bằng cụm từ B", "bỏ cụm từ A" (moi=""), "bổ sung cụm từ B vào sau cụm từ A" (cu="A", moi="A B"),
  sửa đoạn mở đầu của khoản → thay_cum_tu; sửa tên điều → thay_cum_tu với ten_dieu=true. Chép cụm từ đúng từng chữ.
  Một chỉ dẫn liệt kê nhiều vị trí (nhiều Điều, khoản, "đoạn 1", "đoạn 2") thì phải xử lý đủ từng vị trí.
- Văn bản đổi ngày bắt đầu có hiệu lực của chính bộ luật → doi_ngay.

Chữ luật mới: chỉ đưa số dòng dong_tu..dong_den, từ dòng mở ngoặc kép “ đến dòng đóng ngoặc kép ” của đoạn được chép.
Không đưa dòng chỉ dẫn vào khoảng đó. chi_dan là số dòng của câu chỉ dẫn (ví dụ dòng "3. Sửa đổi, bổ sung khoản 2 Điều 173 như sau:").
Số Điều, khoản, điểm đưa dạng "173", "2a", "đ" (không kèm chữ Điều, khoản, điểm).
Gọi nhiều công cụ trong một lượt khi được. Công cụ báo lỗi thì dùng doc_dieu xem Điều hiện tại rồi gọi lại cho đúng.
Xong hết thì trả lời ngắn: đã xử lý bao nhiêu chỉ dẫn, chỉ dẫn nào không xử lý được và vì sao."""

# Một Điều của văn bản sửa đổi là "liên quan" khi có dòng vừa nêu tên một trong 4 bộ luật vừa nói tới việc sửa.
_RE_TEN = re.compile(r"Bộ luật (?:Hình sự|Dân sự|Tố tụng hình sự|Tố tụng dân sự)|" + "|".join(BO_LUAT), re.I)
_RE_SUA = re.compile(r"sửa đổi|bổ sung|bãi bỏ|thay thế|thay (?:cụm )?từ|bỏ (?:cụm )?từ|hiệu lực", re.I)


def de_bai(dong: list[str]) -> str:
    """Văn bản đánh số dòng [n], chỉ giữ phần mở đầu và các Điều liên quan tới 4 bộ luật."""
    moc, trong_ngoac = [], False          # dòng mở đầu từng Điều của chính văn bản (không tính Điều nằm trong ngoặc kép)
    for i, s in enumerate(dong):
        if trong_ngoac:
            trong_ngoac = not _dong_ngoac(s)
        elif _mo_ngoac(s):
            trong_ngoac = True
        elif RE_DIEU.match(s):
            moc.append(i)
    doan = [(0, moc[0] if moc else len(dong))] + list(zip(moc, moc[1:] + [len(dong)]))
    out = []
    for n, (a, b) in enumerate(doan):
        if n == 0 or any(_RE_TEN.search(s) and _RE_SUA.search(s) for s in dong[a:b]):
            out += [f"[{i + 1}] {dong[i]}" for i in range(a, b)]
        else:
            out.append(f"(lược {b - a} dòng: {dong[a][:80]})")
    return "\n".join(out)
