"""Cổng nạp chung (lawdata/nap/chung.py): nhận đúng nhóm, chặn file không có chữ, chuyển đúng file cổng."""
import pytest

from lawdata.nap import chung
from lawdata.kho import config


def test_nap_nham_cong_bi_chan():
    with pytest.raises(chung.LoiCong, match="không có trong cổng sua_doi"):
        chung.nap("sua_doi", "100/2015/QH13", xem_truoc=True)


def test_cong_sua_doi_khong_nhan_tat_ca():
    with pytest.raises(chung.LoiCong, match="không nhận --tat-ca"):
        chung.nap("sua_doi", tat_ca=True)


def test_cong_khong_ton_tai():
    with pytest.raises(chung.LoiCong, match="không có cổng"):
        chung.nap("an_le", "01/2016/AL")


def test_file_khong_co_chu_bi_chan(tmp_path, monkeypatch):
    f = tmp_path / "quet.txt"
    f.write_text("LUẬT\n\n", encoding="utf-8")
    nguon = {"van_ban_sua_doi": [{"so_hieu": "99/2099/QH99", "file": str(f)}]}
    monkeypatch.setattr(config, "doc_nguon", lambda: nguon)
    with pytest.raises(chung.LoiCong, match="E00_KHONG_CO_CHU"):
        chung.nap("sua_doi", "99/2099/QH99", xem_truoc=True)


def test_nghi_quyet_sua_nghi_quyet_di_qua_cong_huong_dan(monkeypatch):
    """Nghị quyết sửa nghị quyết nằm ở huong_dan/sua_nghi_quyet: cổng huong_dan giao cho sua_doi.main."""
    goi = []
    import lawdata.nap.sua_doi as SD
    monkeypatch.setattr(SD, "main", lambda tham: goi.append(tham) or 0)
    assert chung.nap("huong_dan", "01/2022/NQ-HĐTP", xem_truoc=True) == 0
    assert goi == [["--so-hieu", "01/2022/NQ-HĐTP", "--xem-truoc"]]


def test_moi_van_ban_khai_bao_deu_co_chu():
    """Mọi văn bản đang có trong các cổng đều qua được kiểm tra có chữ."""
    for ten, cong in chung.CONG.items():
        for nhom in cong.nhom:
            for v in config.doc_nguon().get(nhom) or []:
                chung.kiem_tra_co_chu(nhom, v["so_hieu"])


@pytest.fixture
def cong_tam(tmp_path, monkeypatch):
    """Các cổng trống trong thư mục tạm: nhận file mà không đụng data_raw thật."""
    goc = config.GOC_DU_AN
    monkeypatch.setattr(config, "THU_MUC", {k: tmp_path / v.relative_to(goc) for k, v in config.THU_MUC.items()})
    monkeypatch.setattr(config, "GOC_DU_AN", tmp_path)
    return goc / "data_raw"


def _mot(thu_muc, mau):
    return next(thu_muc.glob(mau))


def test_dua_file_vao_tu_doc_so_hieu(cong_tam):
    """Không khai báo gì: số hiệu, nhóm, bộ luật của VBHN đều do máy đọc, kể cả khi tên file vô nghĩa."""
    assert chung.nhan_file("bo_luat", _mot(cong_tam / "bo_luat", "*92-2015*"), ten_file="a.docx") == "92/2015/QH13"
    assert chung.nhan_file("sua_doi", _mot(cong_tam / "sua_doi", "12-2017*"), ten_file="b.docx") == "12/2017/QH14"
    assert chung.nhan_file("huong_dan", _mot(cong_tam / "huong_dan", "02-2018*"), ten_file="c.docx") == "02/2018/NQ-HĐTP"
    sua = _mot(cong_tam / "huong_dan" / "sua_nghi_quyet", "01-2022*")
    assert chung.nhan_file("huong_dan", sua, ten_file="d.docx") == "01/2022/NQ-HĐTP"
    assert chung.nhan_file("vbhn", _mot(cong_tam / "vbhn", "*/*135-VBHN*"), ten_file="e.docx") == "135/VBHN-VPQH"
    assert config.tim("nghi_quyet_hdtp_sua_doi", "01/2022/NQ-HĐTP")
    assert config.tim("van_ban_hop_nhat", "135/VBHN-VPQH")["bo_luat"] == "100/2015/QH13"


def test_dua_nham_cong_bi_chan(cong_tam):
    blhs, l12 = _mot(cong_tam / "bo_luat", "*100-2015*"), _mot(cong_tam / "sua_doi", "12-2017*")
    for cong, f in (("bo_luat", l12), ("huong_dan", l12), ("vbhn", l12), ("sua_doi", blhs)):
        with pytest.raises(chung.LoiCong):
            chung.nhan_file(cong, f)
    assert not any(config.doc_nguon().values()), "file bị chặn thì không được cất vào cổng"


def test_nhan_trung_so_hieu_khac_noi_dung_bi_chan(cong_tam, tmp_path):
    f = _mot(cong_tam / "sua_doi", "86-2025*")
    chung.nhan_file("sua_doi", f)
    assert chung.nhan_file("sua_doi", f) == "86/2025/QH15", "đưa lại đúng file đó thì không sao"
    khac = tmp_path / "khac.txt"
    khac.write_text("Luật số: 86/2025/QH15\n" + "chữ " * 100, encoding="utf-8")
    with pytest.raises(chung.LoiCong, match="nội dung khác"):
        chung.nhan_file("sua_doi", khac)


def test_van_ban_dinh_lai_ngay_hieu_luc():
    """NQ 41/2017/QH14: cổng tự đọc ngày hiệu lực mới của BLHS, BLTTHS; không có chỉ dẫn sửa chữ nào."""
    from datetime import date
    from lawdata.nap.sua_doi import dich_bi_sua, phan_tich_van_ban
    kq = phan_tich_van_ban("41/2017/QH14")
    assert kq["doi_hieu_luc"] == {"100/2015/QH13": date(2018, 1, 1), "101/2015/QH13": date(2018, 1, 1)}
    assert kq["hang"] == [] and kq["loai"] == "nq_quoc_hoi"
    assert sorted(dich_bi_sua("41/2017/QH14")) == ["100/2015/QH13", "101/2015/QH13"]
    assert phan_tich_van_ban("12/2017/QH14")["doi_hieu_luc"] == {}


def _viet(path, dong):
    import docx
    d = docx.Document()
    for s in dong:
        d.add_paragraph(s)
    d.save(path)
    return path


def test_bo_luat_moi_thay_bo_luat_cu(cong_tam, tmp_path):
    """Đưa một bộ luật mới vào: tự nhận tên, ngày hiệu lực, bộ luật bị thay; văn bản sau đó chỉ ghi tên thì trỏ bộ luật mới."""
    from datetime import date
    from lawdata.doc.ten_bo_luat import bang_cua_van_ban
    from lawdata.nap.bo_luat import chuan_bi
    moi = ["QUỐC HỘI", "Bộ luật số: 40/2026/QH16", "BỘ LUẬT", "TỐ TỤNG HÌNH SỰ", "Chương I", "QUY ĐỊNH CHUNG",
           "Điều 1. Phạm vi điều chỉnh", "Bộ luật này quy định trình tự, thủ tục tiếp nhận, giải quyết nguồn tin về tội phạm, khởi tố, điều tra.",
           "Điều 2. Nhiệm vụ", "Bộ luật Tố tụng hình sự có nhiệm vụ bảo đảm phát hiện chính xác và xử lý công minh mọi hành vi phạm tội.",
           "Điều 3. Hiệu lực thi hành", "1. Bộ luật này có hiệu lực thi hành từ ngày 01 tháng 3 năm 2027.",
           "2. Quy định tại Điều 2 của Bộ luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2028.",
           "3. Bộ luật Tố tụng hình sự số 101/2015/QH13 hết hiệu lực kể từ ngày Bộ luật này có hiệu lực thi hành."]
    khong_thay = [s for s in moi if "hết hiệu lực" not in s]
    with pytest.raises(chung.LoiCong, match="101/2015/QH13"):
        chung.nhan_file("bo_luat", _viet(tmp_path / "a.docx", khong_thay))
    assert not config.doc_nguon()["bo_luat"], "file bị chặn thì không được cất vào cổng"
    assert chung.nhan_file("bo_luat", _viet(tmp_path / "b.docx", moi)) == "40/2026/QH16"
    cfg, _, _, ds = chuan_bi("40/2026/QH16")
    assert cfg["ten"] == "Bộ luật Tố tụng hình sự" and cfg["ngay_hieu_luc"] == date(2027, 3, 1) and len(ds) == 3
    assert cfg["thay"]["so_hieu"] == "101/2015/QH13" and cfg["ngay_rieng"] == {"2": date(2028, 1, 1)}
    nq = lambda nam: ["Hà Nội, ngày 10 tháng 6 năm %d" % nam, "hướng dẫn Điều 3 của Bộ luật Tố tụng hình sự"]  # noqa: E731
    assert bang_cua_van_ban(nq(2026))["tố tụng hình sự"] == "101/2015/QH13"
    assert bang_cua_van_ban(nq(2027))["tố tụng hình sự"] == "40/2026/QH16"


def test_trang_web_giau_ma_loi():
    from web.tong_quan import bo_ma
    assert bo_ma("E06_PHIEN_BAN_DA_DOI: Điều đã đổi") == "Điều đã đổi"
    assert bo_ma("B0: phải xử lý xong trước: 12/2017/QH14") == "phải xử lý xong trước: 12/2017/QH14"
    assert bo_ma("Điều 5 BLTTHS và Nghị quyết 02/2018/NQ-HĐTP") == "Điều 5 BLTTHS và Nghị quyết 02/2018/NQ-HĐTP"
