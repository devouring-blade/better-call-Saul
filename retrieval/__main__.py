"""Dòng lệnh của tầng truy xuất.

  python -m retrieval index [ngày]   cắt chunk từ kho luật, mã hóa vector, dựng bảng Điều đi kèm
  python -m retrieval evaluate       đo bộ tìm trên benchmark (không gọi LLM, đọc câu trả lời LLM đã cất)
  python -m retrieval tim "câu hỏi"  thử tìm một câu
"""
from __future__ import annotations

import sys

from retrieval import chunk, companion, evaluate
from retrieval.search import TimKiem


def main() -> None:
    viec, tham_so = (sys.argv[1:2] or ["index"])[0], sys.argv[2:]
    if viec == "index":
        kq = chunk.tao(tham_so[0] if tham_so else None)
        print(f"{kq['dieu']} Điều -> {kq['chunk']} chunk; dài hơn {chunk.TAU} âm tiết: {kq['dai_hon_tau']}; "
              f"đọc khoản lỗi: {kq['doc_loi'] or 'không'}")
        ts = TimKiem()                                                    # mã hóa chunk và doc2query còn thiếu
        print(f"vector: {len(ts.chunks)} chunk, {len(ts.dq_dieu)} câu doc2query")
        print("Điều đi kèm:", companion.dung())
    elif viec == "evaluate":
        kq = evaluate.danh_gia()
        for ten, so in (("ket_qua", "so_cau"), ("ket_qua_dieu_chung", "so_cau_dieu_chung")):
            print(f"\n{ten}: {kq[so]} câu\n{'':26}" + "".join(f"{c:>8}" for c in evaluate.COT))
            for t, x in kq[ten].items():
                print(f"{t:26}" + "".join(f"{x[c]:>8.4f}" for c in evaluate.COT))
    elif viec == "tim":
        ts = TimKiem()
        for x in companion.de_cu(ts.tim(" ".join(tham_so))):
            print(f"{x['ma']:14} {x['nguon']:10} {ts.doan_khop(x['ma'], ' '.join(tham_so))[:90]!r}")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
