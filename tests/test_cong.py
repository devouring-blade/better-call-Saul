"""Cổng nạp chung (lawdata/cong/chung.py): nhận đúng nhóm, chặn file không có chữ, chuyển đúng file cổng."""
import pytest

from lawdata.cong import chung
from lawdata.nen import config


def test_nap_nham_cong_bi_chan():
    with pytest.raises(chung.LoiCong, match="không có trong nhóm van_ban_sua_doi"):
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
    nguon = {"van_ban_sua_doi": [{"so_hieu": "99/2099/QH99", "bo_luat": ["100/2015/QH13"], "file": str(f)}]}
    monkeypatch.setattr(config, "doc_nguon", lambda: nguon)
    with pytest.raises(chung.LoiCong, match="E00_KHONG_CO_CHU"):
        chung.nap("sua_doi", "99/2099/QH99", xem_truoc=True)


def test_nghi_quyet_sua_nghi_quyet_di_qua_cong_huong_dan(monkeypatch):
    """Nghị quyết sửa nghị quyết khai báo ở nhóm nghi_quyet_hdtp_sua_doi: cổng huong_dan giao cho sua_doi.main."""
    goi = []
    import lawdata.cong.sua_doi as SD
    monkeypatch.setattr(SD, "main", lambda tham: goi.append(tham) or 0)
    assert chung.nap("huong_dan", "01/2022/NQ-HĐTP", xem_truoc=True) == 0
    assert goi == [["--so-hieu", "01/2022/NQ-HĐTP", "--xem-truoc"]]


def test_moi_van_ban_khai_bao_deu_co_chu():
    """Mọi văn bản đang khai báo trong nguon.yaml đều qua được kiểm tra có chữ."""
    for ten, cong in chung.CONG.items():
        for nhom in cong.nhom:
            for v in config.doc_nguon().get(nhom) or []:
                chung.kiem_tra_co_chu(nhom, v["so_hieu"])
