"""Công cụ của agent sửa đổi (LangChain). Mỗi công cụ là một hàm gắn @tool: tên hàm là tên công cụ, docstring là lời tả
gửi cho model (phần Args tả từng tham số), kiểu của tham số thành JSON schema.

PhienSua giữ trạng thái của một lần xử lý một văn bản: các Điều đang sửa dở và danh sách lệnh đã nhận.
  cong_cu()  6 hàm @tool, chỉ nhận tham số rồi chuyển cho goi()
  goi()      việc thật: kiểm tra, áp thử lệnh vào Điều, ghi lệnh; không áp được thì ném LoiLenh để agent sửa

Agent không tự gõ chữ luật:
  - chữ luật mới = các dòng [từ..đến] của chính văn bản sửa đổi, code tự chép (agent chỉ đưa số dòng);
  - cụm từ mới (thay_cum_tu) phải có thật trong văn bản sửa đổi;
  - khoản, điểm, cụm từ cũ phải có thật trong Điều đang có hiệu lực.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

from langchain_core.tools import tool

from law_store import store
from law_store.document import doc_file, lay_thong_tin

BO_LUAT = {"100/2015/QH13": "Bộ luật Hình sự 2015", "101/2015/QH13": "Bộ luật Tố tụng hình sự 2015",
           "91/2015/QH13": "Bộ luật Dân sự 2015", "92/2015/QH13": "Bộ luật Tố tụng dân sự 2015"}
BoLuat = Literal["100/2015/QH13", "101/2015/QH13", "91/2015/QH13", "92/2015/QH13"]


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

    def cong_cu(self) -> list:
        """6 công cụ của agent. Chúng là hàm con để dùng được self (văn bản đang xử lý); việc thật nằm ở goi()."""

        @tool(parse_docstring=True)
        def doc_dieu(bo_luat: BoLuat, dieu: str) -> str:
            """Xem Điều đang có hiệu lực (sau các lệnh đã gọi).

            Args:
                bo_luat: số hiệu bộ luật
                dieu: số Điều
            """
            return self.goi("doc_dieu", {"bo_luat": bo_luat, "dieu": dieu})

        @tool(parse_docstring=True)
        def thay(bo_luat: BoLuat, dieu: str, dong_tu: int, dong_den: int, chi_dan: int,
                 khoan: str = "", diem: str = "") -> str:
            """Thay cả Điều / một khoản / một điểm bằng các dòng dong_tu..dong_den của văn bản. Điều chưa có thì thành Điều mới.

            Args:
                bo_luat: số hiệu bộ luật
                dieu: số Điều
                dong_tu: dòng đầu của chữ luật mới
                dong_den: dòng cuối của chữ luật mới
                chi_dan: số dòng của câu chỉ dẫn
                khoan: số khoản; bỏ trống nếu là cả Điều
                diem: tên điểm; bỏ trống nếu là cả khoản
            """
            return self.goi("thay", {"bo_luat": bo_luat, "dieu": dieu, "dong_tu": dong_tu, "dong_den": dong_den,
                                     "chi_dan": chi_dan, "khoan": khoan, "diem": diem})

        @tool(parse_docstring=True)
        def chen(bo_luat: BoLuat, dieu: str, dong_tu: int, dong_den: int, chi_dan: int,
                 khoan: str = "", diem: str = "") -> str:
            """Chèn các dòng dong_tu..dong_den vào cuối Điều, cuối khoản (nêu khoan) hoặc ngay sau một điểm (nêu khoan và diem).

            Args:
                bo_luat: số hiệu bộ luật
                dieu: số Điều
                dong_tu: dòng đầu của chữ luật mới
                dong_den: dòng cuối của chữ luật mới
                chi_dan: số dòng của câu chỉ dẫn
                khoan: số khoản; bỏ trống nếu chèn vào cuối Điều
                diem: tên điểm; bỏ trống nếu chèn vào cuối khoản
            """
            return self.goi("chen", {"bo_luat": bo_luat, "dieu": dieu, "dong_tu": dong_tu, "dong_den": dong_den,
                                     "chi_dan": chi_dan, "khoan": khoan, "diem": diem})

        @tool(parse_docstring=True)
        def bai_bo(bo_luat: BoLuat, dieu: list[str], chi_dan: int,
                   khoan: str = "", diem: str = "", chuong: str = "") -> str:
            """Bãi bỏ cả Điều, một khoản hoặc một điểm. Bãi bỏ cả chương: đưa chuong, để dieu rỗng.

            Args:
                bo_luat: số hiệu bộ luật
                dieu: một hoặc nhiều số Điều
                chi_dan: số dòng của câu chỉ dẫn
                khoan: số khoản; bỏ trống nếu là cả Điều
                diem: tên điểm; bỏ trống nếu là cả khoản
                chuong: số La Mã của chương, ví dụ XII
            """
            return self.goi("bai_bo", {"bo_luat": bo_luat, "dieu": dieu, "chi_dan": chi_dan,
                                       "khoan": khoan, "diem": diem, "chuong": chuong})

        @tool(parse_docstring=True)
        def thay_cum_tu(bo_luat: BoLuat, dieu: list[str], cu: str, moi: str, chi_dan: int,
                        khoan: str = "", diem: str = "", ten_dieu: bool = False) -> str:
            """Thay cụm từ cu bằng moi (moi rỗng = bỏ cụm từ) trong khoản / điểm; không nêu khoản thì thay trong cả Điều kể cả tên Điều.

            Args:
                bo_luat: số hiệu bộ luật
                dieu: một hoặc nhiều số Điều
                cu: cụm từ đang có, chép đúng từng chữ
                moi: cụm từ thay vào; rỗng nếu chỉ bỏ cụm từ cũ
                chi_dan: số dòng của câu chỉ dẫn
                khoan: số khoản; bỏ trống nếu là cả Điều
                diem: tên điểm; bỏ trống nếu là cả khoản
                ten_dieu: đặt true nếu chỉ sửa tên Điều
            """
            return self.goi("thay_cum_tu", {"bo_luat": bo_luat, "dieu": dieu, "cu": cu, "moi": moi, "chi_dan": chi_dan,
                                            "khoan": khoan, "diem": diem, "ten_dieu": ten_dieu})

        @tool(parse_docstring=True)
        def doi_ngay(bo_luat: BoLuat, ngay: str, chi_dan: int) -> str:
            """Đổi ngày bắt đầu có hiệu lực của cả bộ luật.

            Args:
                bo_luat: số hiệu bộ luật
                ngay: ngày mới, dạng YYYY-MM-DD
                chi_dan: số dòng của câu chỉ dẫn
            """
            return self.goi("doi_ngay", {"bo_luat": bo_luat, "ngay": ngay, "chi_dan": chi_dan})

        return [doc_dieu, thay, chen, bai_bo, thay_cum_tu, doi_ngay]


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
