"""Kiểm thử data_processing/ (tầng 1): không cần DB, không gọi LLM."""
from experiments.data_processing.b2_sua_doi.ap_dung import ap
from experiments.data_processing.b2_sua_doi.doc_lenh import doc_lenh
from experiments.data_processing.b4_doi_chieu.cham import cham, khoa
from experiments.data_processing.van_ban import doc_van_ban

GOC = """QUỐC HỘI
Luật số: 99/2030/QH20
CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM
Độc lập - Tự do - Hạnh phúc
BỘ LUẬT
THỬ NGHIỆM
Căn cứ Hiến pháp nước Cộng hòa xã hội chủ nghĩa Việt Nam;
Phần thứ nhất
NHỮNG QUY ĐỊNH CHUNG
Chương I
ĐIỀU KHOẢN CƠ BẢN
Điều 1. Phạm vi
Bộ luật này quy định việc thử.
Điều 2. Sửa luật khác
1. Sửa Điều 5 của Luật X như sau:
“Điều 5. Nội dung trích
a) Không được cắt thành Điều riêng.”
2. Các trường hợp:
a) Trường hợp một;
b) Trường hợp hai.
Điều 3. Hiệu lực thi hành
1. Bộ luật này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2031, trừ Điều 2 có hiệu lực từ ngày 01 tháng 01 năm 2032.
2. Bộ luật thử nghiệm số 10/2010/QH12 hết hiệu lực kể từ ngày Bộ luật này có hiệu lực.
Bộ luật này đã được Quốc hội nước Cộng hòa xã hội chủ nghĩa Việt Nam khóa XX thông qua ngày 20 tháng 11 năm 2030.
CHỦ TỊCH QUỐC HỘI
Nguyễn Văn A
"""


def _goc(tmp_path):
    f = tmp_path / "goc.txt"
    f.write_text(GOC, encoding="utf-8")
    return doc_van_ban(f)[0]


def test_buoc1_doc_thong_tin_va_cat(tmp_path):
    vb = _goc(tmp_path)
    assert vb["so_hieu"] == "99/2030/QH20"
    assert vb["ten"] == "Bộ luật thử nghiệm"
    assert vb["ngay_ban_hanh"] == "2030-11-20"
    assert vb["ngay_hieu_luc"] == "2031-07-01"      # một ngày chung, bỏ qua ngoại lệ
    assert vb["thay_the"] == ["10/2010/QH12"]
    assert [d["so"] for d in vb["dieu"]] == ["1", "2", "3"]   # "Điều 5" trong ngoặc kép không bị cắt riêng
    d2 = vb["dieu"][1]
    assert d2["chuong"] == "Chương I - ĐIỀU KHOẢN CƠ BẢN"
    assert [p["so"] for p in d2["khoan"][1]["diem"]] == ["a", "b"]
    assert "CHỦ TỊCH" not in vb["dieu"][-1]["noi_dung"]
    assert vb["canh_bao"] == []


def test_buoc2_ap_sua_doi_theo_ngay(tmp_path):
    goc = _goc(tmp_path)
    dong = ["Điều 1. Sửa đổi, bổ sung một số điều của Bộ luật Hình sự",
            "1. Sửa đổi, bổ sung khoản 2 Điều 2 như sau:", "“2. Các trường hợp mới:", "a) Trường hợp ba.”",
            "2. Bổ sung Điều 3a vào sau Điều 3 như sau:", "“Điều 3a. Điều mới", "Nội dung Điều mới.”",
            "3. Bãi bỏ Điều 1."]
    sd = {"so_hieu": "1/2035/QH20", "ngay_hieu_luc": "2035-01-01", **doc_lenh("1/2035/QH20", dong, dung_llm=False)}
    assert not sd["khong_hieu"] and len(sd["lenh"]) == 3
    for x in sd["lenh"]:
        x["dich_van_ban"] = goc["so_hieu"]       # bộ luật thử thay cho BLHS
    ls, loi = ap(goc, [sd])
    assert loi == []
    assert [(b["tu"], b["den"]) for b in ls["2"]] == [("2031-07-01", "2035-01-01"), ("2035-01-01", None)]
    assert "Trường hợp ba" in ls["2"][-1]["noi_dung"] and "Trường hợp một" in ls["2"][0]["noi_dung"]
    assert ls["3a"][0]["tu"] == "2035-01-01" and ls["3a"][0]["chuong"].startswith("Chương I")
    assert ls["1"][-1]["bai_bo"] and ls["1"][-1]["tu"] == "2035-01-01"

    # Bước 4: VBHN giả = đúng kết quả mong đợi -> khớp hết
    vbhn = {"so_hieu": "1/VBHN", "luat_gop": [{"so_hieu": "1/2035/QH20"}],
            "dieu": [{"so": so, **ds[-1]} for so, ds in ls.items() if not ds[-1]["bai_bo"]]}
    kq = cham(vbhn, goc, [sd])
    assert kq["ty_le_khop"] == 1.0 and not kq["lech"]


def test_buoc4_bo_qua_khac_biet_bien_tap():
    assert khoa("Hiệu lực", "1. Thoả thuận, hoà giải;\nb) (được bãi bỏ)") == khoa("Hiệu lực", "1. Thỏa thuận hòa giải.")
    assert khoa("", "phạt tù 02 năm") != khoa("", "phạt tù 03 năm")
