"""6 công cụ của agent sửa đổi (LangChain). Mỗi công cụ là một hàm gắn @tool: tên hàm là tên công cụ, docstring là lời
tả gửi cho model (phần Args tả từng tham số), kiểu của tham số thành JSON schema."""
from __future__ import annotations

from typing import Literal

from langchain_core.tools import tool

from law_builder.amend.session import PhienSua

BoLuat = Literal["100/2015/QH13", "101/2015/QH13", "91/2015/QH13", "92/2015/QH13"]


def tao_cong_cu(phien: PhienSua) -> list:
    """6 công cụ gắn với một phiên xử lý. Chúng chỉ nhận tham số rồi chuyển cho phien.goi(), nơi làm việc thật."""

    @tool(parse_docstring=True)
    def doc_dieu(bo_luat: BoLuat, dieu: str) -> str:
        """Xem Điều đang có hiệu lực (sau các lệnh đã gọi).

        Args:
            bo_luat: số hiệu bộ luật
            dieu: số Điều
        """
        return phien.goi("doc_dieu", {"bo_luat": bo_luat, "dieu": dieu})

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
        return phien.goi("thay", {"bo_luat": bo_luat, "dieu": dieu, "dong_tu": dong_tu, "dong_den": dong_den,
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
        return phien.goi("chen", {"bo_luat": bo_luat, "dieu": dieu, "dong_tu": dong_tu, "dong_den": dong_den,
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
        return phien.goi("bai_bo", {"bo_luat": bo_luat, "dieu": dieu, "chi_dan": chi_dan,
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
        return phien.goi("thay_cum_tu", {"bo_luat": bo_luat, "dieu": dieu, "cu": cu, "moi": moi, "chi_dan": chi_dan,
                                        "khoan": khoan, "diem": diem, "ten_dieu": ten_dieu})

    @tool(parse_docstring=True)
    def doi_ngay(bo_luat: BoLuat, ngay: str, chi_dan: int) -> str:
        """Đổi ngày bắt đầu có hiệu lực của cả bộ luật.

        Args:
            bo_luat: số hiệu bộ luật
            ngay: ngày mới, dạng YYYY-MM-DD
            chi_dan: số dòng của câu chỉ dẫn
        """
        return phien.goi("doi_ngay", {"bo_luat": bo_luat, "ngay": ngay, "chi_dan": chi_dan})

    return [doc_dieu, thay, chen, bai_bo, thay_cum_tu, doi_ngay]
