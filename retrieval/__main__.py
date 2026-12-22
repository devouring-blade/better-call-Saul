"""Dòng lệnh của tầng truy xuất.

  python -m retrieval index [ngày]   bước 1: cắt chunk từ kho luật, mã hóa vector, dựng bảng Điều đi kèm
  python -m retrieval evaluate       đo bộ tìm trên benchmark (không gọi LLM, đọc câu trả lời LLM đã cất)
  python -m retrieval tim "câu hỏi"  thử bước 2 và 3 trên một câu: tìm rồi đề cử, chưa lọc (không gọi LLM)
"""
from __future__ import annotations

import sys

from retrieval import companion, evaluate, pipeline
from retrieval.index import chunk, companion_table


def index(ngay: str | None) -> None:
    kq = chunk.tao(ngay)
    print(f"{kq['dieu']} Điều -> {kq['chunk']} chunk; dài hơn {chunk.TAU} âm tiết: {kq['dai_hon_tau']}; "
          f"đọc khoản lỗi: {kq['doc_loi'] or 'không'}")
    ts = pipeline.bo_tim()                                                # mã hóa chunk và doc2query còn thiếu
    print(f"vector: {len(ts.chunks)} chunk, {len(ts.dq_dieu)} câu doc2query")
    print("Điều đi kèm:", companion_table.dung())


def in_danh_gia() -> None:
    kq = evaluate.danh_gia()
    for ten, so in (("ket_qua", "so_cau"), ("ket_qua_dieu_chung", "so_cau_dieu_chung")):
        print(f"\n{ten}: {kq[so]} câu\n{'':26}" + "".join(f"{c:>8}" for c in evaluate.COT))
        for t, x in kq[ten].items():
            print(f"{t:26}" + "".join(f"{x[c]:>8.4f}" for c in evaluate.COT))


def tim(cau_hoi: str) -> None:
    ts = pipeline.bo_tim()
    for x in companion.de_cu(ts.tim(cau_hoi)):
        print(f"{x['ma']:14} {x['nguon']:10} {ts.doan_khop(x['ma'], cau_hoi)[:90]!r}")


if __name__ == "__main__":
    viec, tham_so = (sys.argv[1:2] or ["index"])[0], sys.argv[2:]
    if viec == "index":
        index(tham_so[0] if tham_so else None)
    elif viec == "evaluate":
        in_danh_gia()
    elif viec == "tim":
        tim(" ".join(tham_so))
    else:
        raise SystemExit(__doc__)
