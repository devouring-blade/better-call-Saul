"""Công cụ của agent: schema đầu vào nhận và báo lỗi đúng, vài phép tính. Không gọi LLM."""
from datetime import date

import pytest
from pydantic import ValidationError

from agent.tools import CONG_CU, articles, calculate, schemas


def test_so_dieu_va_ngay_duoc_doc_ve_mot_dang():
    x = schemas.DocDieuLuat(bo_luat="BLHS", so_dieu="Điều 217a.", ngay="2020-05-01")
    assert (x.so_dieu, x.ngay) == ("217a", date(2020, 5, 1))
    x = schemas.DocDieuLuat(bo_luat="BLHS", so_dieu=173, ngay="")                              # model hay điền "" cho ô bỏ trống
    assert (x.so_dieu, x.ngay) == ("173", None)


@pytest.mark.parametrize("schema, dau_vao, o_sai", [
    (schemas.DocDieuLuat, {"bo_luat": "blhs", "so_dieu": "173"}, "bo_luat"),
    (schemas.DocDieuLuat, {"bo_luat": "BLHS", "so_dieu": "một"}, "so_dieu"),
    (schemas.DocDieuLuat, {"bo_luat": "BLHS", "so_dieu": "173", "ngay": "31/01/2026"}, "ngay"),
    (schemas.SoSanhDieu, {"bo_luat": "BLHS", "so_dieu": "173", "ngay_cu": ""}, "ngay_cu"),     # bắt buộc, không được trống
    (schemas.TinhNgay, {"ngay_bat_dau": "2026-02-30"}, "ngay_bat_dau"),                        # ngày không có thật
    (schemas.TimVanBanHuongDan, {"truy_van": "án treo", "so_ket_qua": 16}, "so_ket_qua"),
])
def test_dau_vao_sai_bi_bao_dung_o(schema, dau_vao, o_sai):
    with pytest.raises(ValidationError) as e:
        schema(**dau_vao)
    assert [x["loc"] for x in e.value.errors()] == [(o_sai,)]


def test_moi_tham_so_deu_co_loi_ta_cho_model():
    for c in CONG_CU:
        if not isinstance(c, dict):                                                            # trừ tìm web, chạy phía Anthropic
            thieu = [k for k, v in c.tool_call_schema.model_json_schema()["properties"].items() if not v.get("description")]
            assert c.description and not thieu, (c.name, thieu)


def test_doc_dung_ban_co_hieu_luc_vao_ngay_hoi():
    def doc(**ngay):
        return articles.doc_dieu_luat.invoke({"bo_luat": "BLTTHS", "so_dieu": "496"} | ngay)
    assert "không có hiệu lực vào ngày 2010-01-01" in doc(ngay="2010-01-01")["loi"]            # trước khi có bộ luật 2015
    assert doc(ngay="2019-05-01")["hieu_luc"]["tu"] <= "2019-05-01"


def test_cho_khac_giua_hai_ban():
    assert articles._cho_khac("phạt tù từ 6 tháng đến 3 năm", "phạt tù từ 1 năm đến 3 năm") == [
        {"ngu_canh": "phạt tù từ", "bo": "6 tháng", "them": "1 năm"}]


def test_tinh_ngay_va_tinh_lai():
    ket_qua = calculate.tinh_ngay.invoke({"ngay_bat_dau": "2026-01-31", "so_luong": 1, "don_vi": "thang"})
    assert ket_qua["ket_qua"] == "2026-02-28"                                                  # tháng 2 không có ngày 31
    assert "loi" in calculate.tinh_ngay.invoke({"ngay_bat_dau": "2026-01-31", "so_luong": 9000, "don_vi": "nam"})
    lai = calculate.tinh_lai.invoke({"so_tien": 100_000_000, "lai_suat_nam": 10, "tu_ngay": "2025-01-01", "den_ngay": "2026-01-01"})
    assert (lai["so_ngay"], lai["tien_lai"]) == (365, 10_000_000)
