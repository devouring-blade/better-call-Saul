"""Một lần agent xử lý một văn bản sửa đổi: giữ các Điều đang sửa dở và danh sách lệnh đã nhận.

Agent không tự gõ chữ luật:
  - chữ luật mới = các dòng [từ..đến] của chính văn bản sửa đổi, code tự chép (agent chỉ đưa số dòng);
  - cụm từ mới (thay_cum_tu) phải có thật trong văn bản sửa đổi;
  - khoản, điểm, cụm từ cũ phải có thật trong Điều đang có hiệu lực, không thì ném LoiLenh để agent sửa.
"""
from __future__ import annotations

import re
from pathlib import Path

from law_builder import store
from law_builder.parse.docx_reader import doc_file
from law_builder.parse.metadata import lay_thong_tin


def _so(x) -> str | None:
    """'Điều 51.', 'khoản 2', 'a)' -> '51', '2', 'a'; rỗng -> None."""
    return re.sub(r"(?i)^(điều|khoản|điểm)\s*", "", str(x)).strip(" .)") or None


class PhienSua:
    """Một lần agent xử lý một văn bản: giữ các Điều đang sửa dở và danh sách lệnh đã nhận."""

    def __init__(self, path: str | Path):
        self.dong = doc_file(path)
        self.vb = {**lay_thong_tin(self.dong), "file": Path(path).name, "lenh": [], "duyet": {}}
        self.toan_van = " ".join(self.dong)
        truoc = [v for v in store.tat_ca(store.DE_XUAT)              # các văn bản sửa đổi có hiệu lực trước văn bản này
                 if v["so_hieu"] != self.vb["so_hieu"] and v["ngay_hieu_luc"] <= self.vb["ngay_hieu_luc"]]
        self.hien = {}      # (bộ luật, số Điều) -> Điều đang có hiệu lực ngay trước văn bản này, rồi sau từng lệnh
        for goc in store.tat_ca(store.GOC):
            dieu, _ = store.dung(goc, truoc, nhan=(store.DUYET, store.CHO))
            for so, cac_ban in dieu.items():
                self.hien[goc["so_hieu"], so] = store._mo(cac_ban[-1])

    def _trich(self, tu: int, den: int) -> list[str]:
        """Các dòng tu..den của văn bản, bỏ ngoặc kép bao ngoài."""
        if not 1 <= tu <= den <= len(self.dong):
            raise store.LoiLenh(f"số dòng {tu}..{den} không hợp lệ")
        ds = self.dong[tu - 1:den]
        if ds[0].startswith(("“", '"')):
            ds[0] = ds[0][1:]
        if ds[-1].count("”") > ds[-1].count("“"):               # ngoặc đóng của đoạn trích, không phải của chữ luật
            ds[-1] = re.sub(r"”[.;,]*$", "", ds[-1])
        return [s.strip() for s in ds if s.strip()]

    def goi(self, ten: str, vao: dict) -> str:
        """Thực hiện một lần gọi công cụ (ten, tham số), trả câu báo lại cho agent. Lỗi thì ném LoiLenh."""
        bo = vao["bo_luat"]
        dieu = vao.get("dieu", "*")                                 # agent đưa một số Điều hoặc một danh sách
        cac_dieu = [_so(x) for x in (dieu if isinstance(dieu, list) else [dieu])]
        if vao.get("chuong"):               # bãi bỏ cả chương: lấy mọi Điều của chương đó trong bộ luật gốc
            dau_ten_chuong = f"Chương {vao['chuong']} "
            cac_dieu = [so for so, cac_ban in store.doc(store.GOC, bo)["dieu"].items()
                        if (cac_ban[0]["chuong"] or "").startswith(dau_ten_chuong)]
        if ten == "doc_dieu":
            d = self.hien.get((bo, cac_dieu[0]))
            if not d or d["bai_bo"]:
                return "Điều này chưa có hoặc đã bãi bỏ."
            return "\n".join([d["tieu_de"], *d["dong"]])
        lenh = {"lenh": ten, "bo_luat": bo, "chi_dan": self.dong[vao["chi_dan"] - 1][:300],
                "khoan": _so(vao.get("khoan") or ""), "diem": _so(vao.get("diem") or "")}
        if ten == "doi_ngay":
            self.vb["lenh"].append({**lenh, "dieu": "*", "ngay": vao["ngay"]})
            return "đã ghi"
        if ten in ("thay", "chen"):
            lenh["moi"] = self._trich(vao["dong_tu"], vao["dong_den"])
        elif ten == "thay_cum_tu":
            lenh.update(cu=vao["cu"], moi=vao["moi"], ten_dieu=bool(vao.get("ten_dieu")))
            them = vao["moi"].replace(vao["cu"], " ").strip()      # phần chữ mới thật sự
            van = self.toan_van.lower()                            # không xét hoa thường: cụm từ có thể đứng đầu câu
            if vao["moi"].lower() not in van and them.lower() not in van:
                raise store.LoiLenh(f"cụm từ mới «{vao['moi']}» không có trong văn bản sửa đổi")
        bao = []
        for dieu in cac_dieu:
            try:
                self.hien[bo, dieu] = store.ap_lenh(self.hien.get((bo, dieu)), {**lenh, "dieu": dieu})
                self.vb["lenh"].append({**lenh, "dieu": dieu})
                bao.append(f"Điều {dieu}: đã ghi")
            except store.LoiLenh as e:
                bao.append(f"Điều {dieu}: LỖI - {e}")
        if all("LỖI" in s for s in bao):
            raise store.LoiLenh("; ".join(bao))
        return "; ".join(bao)
