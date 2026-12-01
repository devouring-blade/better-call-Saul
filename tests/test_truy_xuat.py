"""Khung thí nghiệm truy xuất (retrieval/). Không cần DB: kho dựng tay trong bộ nhớ."""
from datetime import date

import numpy as np
import pytest

from retrieval import bo_danh_gia as B
from retrieval import chi_so
from retrieval.bm25 import BM25, tach_tu
from retrieval.embedding import BoDem, BoTimEmbedding
from retrieval.kho import Kho, PhienBan
from retrieval.tim import KetHop, tim

BLDS, BLHS = "91/2015/QH13", "100/2015/QH13"


def _pb(ma, sh, d, td, nd, tu, den=None):
    return PhienBan(ma, sh, d, td, nd, tu, den)


@pytest.fixture
def kho():
    return Kho([
        _pb("a1", BLDS, "623", "Thời hiệu thừa kế", "1. Thời hiệu yêu cầu chia di sản là 30 năm đối với bất động sản.\n2. Mười năm.", date(2017, 1, 1)),
        _pb("a2", BLDS, "651", "Người thừa kế theo pháp luật", "Hàng thừa kế thứ nhất gồm vợ, chồng, cha, mẹ, con.", date(2017, 1, 1)),
        _pb("b1", BLHS, "40", "Tử hình", "Tử hình áp dụng với tội tham ô tài sản.", date(2018, 1, 1), date(2025, 7, 1)),
        _pb("b2", BLHS, "40", "Tử hình", "Tử hình không áp dụng với tội tham ô.", date(2025, 7, 1)),
        _pb("c1", BLHS, "173", "Tội trộm cắp tài sản", "Người nào trộm cắp tài sản trị giá từ 2.000.000 đồng.", date(2018, 1, 1)),
    ])


def test_chi_so_dung_vi_du_trong_bao_cao():
    # Ví dụ đã giải thích cho người dùng: nhãn 6 Điều, Điều đúng đầu tiên ở hạng 2
    dung = {"221", "236", "623", "651", "656", "660"}
    ds = ["650", "651", "623", "612", "660", "656", "613", "236", "649", "614"]
    assert chi_so.cham(ds, dung, 5) == pytest.approx({"hit": 1.0, "recall": 0.5, "mrr": 0.5, "ndcg": chi_so.cham(ds, dung, 5)["ndcg"]})
    assert chi_so.cham(ds, dung, 10)["recall"] == pytest.approx(5 / 6)
    assert chi_so.cham(["x"], {"x"}, 10)["ndcg"] == 1.0
    assert chi_so.cham(["y", "z"], {"x"}, 10) == {"hit": 0.0, "recall": 0.0, "mrr": 0.0, "ndcg": 0.0}


def test_doc_nhan():
    n = B.doc_nhan("BLDS Điều 651 khoản 1,3")
    assert (n.so_hieu, n.so_dieu, n.khoan) == (BLDS, "651", ("1", "3"))
    assert B.doc_nhan("blhs 173").dieu == (BLHS, "173")
    assert B.doc_nhan("BLHS Điều 51 khoản 1 điểm a, b").diem == ("a", "b")
    with pytest.raises(ValueError):
        B.doc_nhan("Điều 623 BLDS")


def test_kiem_tra_gan_phien_ban_va_loai_cau_sai(kho):
    dong = [
        {"id": "1", "cau_hoi": "tử hình", "nhan": "BLHS Điều 40", "ngay": "01/03/2025", "loai": "thoi_diem"},
        {"id": "2", "cau_hoi": "tử hình", "nhan": ["BLHS Điều 40"], "ngay": "2025-08-01", "loai": "thoi_diem"},
        {"id": "3", "cau_hoi": "thiếu ngày", "nhan": "BLHS Điều 40", "loai": "thoi_diem"},
        {"id": "4", "cau_hoi": "Điều không có", "nhan": "BLDS Điều 999"},
        {"id": "5", "cau_hoi": "chưa hiệu lực", "nhan": "BLHS Điều 173", "ngay": "2017-06-01"},
        {"id": "1", "cau_hoi": "trùng id", "nhan": "BLDS Điều 623"},
        {"id": "6", "cau_hoi": "", "nhan": "BLDS Điều 623"},
    ]
    tot, loi = B.kiem_tra(dong, kho, date(2026, 1, 1))
    assert [c.id for c in tot] == ["1", "2"]
    assert tot[0].phien_ban_dung == {"b1"} and tot[1].phien_ban_dung == {"b2"}
    assert len(loi) == 5


def test_bm25_tach_tu_va_xep_hang(kho):
    assert tach_tu("Tử hình", 2) == ["tử", "hình", "tử_hình"]
    bt = BM25("bm25")
    bt.chuan_bi(kho)
    ds = tim(bt, kho, "trộm cắp tài sản", kho.mat_na(date(2026, 1, 1)), n=3)
    assert kho.ds[ds[0]].so_dieu == "173"


def test_loc_thoi_gian_chon_dung_phien_ban(kho):
    bt = BM25("bm25")
    bt.chuan_bi(kho)
    truoc = tim(bt, kho, "tử hình tham ô", kho.mat_na(date(2025, 3, 1)), n=10)
    sau = tim(bt, kho, "tử hình tham ô", kho.mat_na(date(2025, 8, 1)), n=10)
    assert "b1" in [kho.ds[i].ma for i in truoc] and "b2" not in [kho.ds[i].ma for i in truoc]
    assert "b2" in [kho.ds[i].ma for i in sau] and "b1" not in [kho.ds[i].ma for i in sau]
    khong_loc = [kho.ds[i].ma for i in tim(bt, kho, "tử hình tham ô", kho.mat_na(None), n=10)]
    assert {"b1", "b2"} <= set(khong_loc)


class _CoDinh:
    def __init__(self, ten, diem):
        self.ten, self.diem = ten, np.array(diem, dtype=float)

    def chuan_bi(self, kho):
        pass

    def cham_diem(self, cau_hoi):
        return self.diem


def test_ket_hop_rrf_va_trong_so(kho):
    mn = kho.mat_na(None)
    a = _CoDinh("a", [5, 4, 3, 2, 1])
    b = _CoDinh("b", [1, 2, 3, 4, 5])
    rrf = KetHop("rrf", [a, b], cach="rrf", k=60)
    rrf.chuan_bi(kho)
    d = rrf.cham_diem("q", mn)
    assert d[0] == pytest.approx(1 / 61 + 1 / 65)
    assert d[2] == pytest.approx(2 / 63)
    ts = KetHop("ts", [a, b], cach="trong_so", trong_so=[1, 0])
    ts.chuan_bi(kho)
    assert list(ts.cham_diem("q", mn)) == pytest.approx([1, 0.75, 0.5, 0.25, 0])
    mn2 = mn.copy()
    mn2[0] = False
    assert ts.cham_diem("q", mn2)[0] == -np.inf


class _MaHoaGia:
    model = "gia"
    lo = 2

    def __init__(self):
        self.goi = 0

    def ma_hoa(self, ds, loai):
        self.goi += 1
        return [[t.count("tử"), t.count("trộm"), t.count("thừa kế"), 1.0] for t in ds]


def test_embedding_chia_khoan_va_luu_dem(kho, tmp_path):
    mh = _MaHoaGia()
    bt = BoTimEmbedding("gia", mh, chia="khoan", bo_dem=BoDem("gia", tmp_path))
    bt.chuan_bi(kho)
    assert len(bt.thuoc) == 6          # Điều 623 có 2 khoản -> 2 đoạn
    ds = tim(bt, kho, "trộm", kho.mat_na(date(2026, 1, 1)), n=1)
    assert kho.ds[ds[0]].so_dieu == "173"
    so_goi = mh.goi
    bt2 = BoTimEmbedding("gia", mh, chia="khoan", bo_dem=BoDem("gia", tmp_path))
    bt2.chuan_bi(kho)
    bt2.cham_diem("trộm")
    assert mh.goi == so_goi            # lần hai đọc từ đệm, không gọi lại


def test_xep_lai_chi_dao_thu_tu_phan_dau(kho):
    class Nguoc:
        ten = "nguoc"

        def cham(self, q, ds):
            return list(range(len(ds)))   # văn bản cuối được điểm cao nhất
    a = _CoDinh("a", [5, 4, 3, 2, 1])
    goc = tim(a, kho, "q", kho.mat_na(None), n=5)
    moi = tim(a, kho, "q", kho.mat_na(None), n=5, xep_lai=Nguoc(), so_xep_lai=3)
    assert moi == goc[:3][::-1] + goc[3:]


def test_kiem_dinh_ghep_cap_tat_dinh():
    a = [1.0] * 30
    b = [0.0] * 30
    g = chi_so.ghep_cap(a, b)
    assert g["chenh"] == 1.0 and g["p"] < 0.001
    assert chi_so.ghep_cap(a, a)["p"] == 1.0
    assert chi_so.ghep_cap([1, 0, 1, 0], [0, 1, 0, 1]) == chi_so.ghep_cap([1, 0, 1, 0], [0, 1, 0, 1])


def test_lam_sach_bo_vang(kho):
    from retrieval import lam_sach_bo_vang as L
    q = "Người thừa kế yêu cầu chia di sản trong thời hạn bao lâu kể từ khi mở thừa kế vậy ạ?"
    cau = [
        {"id": "v0001", "cau_hoi": q, "nhan": "BLDS Điều 623", "ngay": "", "loai": "noi_dung", "tra_loi": "", "nguon": ""},
        {"id": "v0002", "cau_hoi": "Về đại diện", "nhan": "BLDS Điều 623", "ngay": "", "loai": "noi_dung", "tra_loi": "", "nguon": ""},
        {"id": "v0003", "cau_hoi": q.upper(), "nhan": "BLDS Điều 651", "ngay": "", "loai": "noi_dung", "tra_loi": "", "nguon": ""},
        {"id": "v0004", "cau_hoi": "Câu hỏi khác hẳn nhưng agent ghi là trùng với câu số 1 trong danh sách?", "nhan": "BLDS Điều 651", "ngay": "", "loai": "noi_dung", "tra_loi": "", "nguon": ""},
        {"id": "v0005", "cau_hoi": "Năm 2024 người phạm tội tham ô tài sản có bị tử hình không, thưa luật sư?", "nhan": "BLHS Điều 40", "ngay": "01/03/2024", "loai": "noi_dung", "tra_loi": "", "nguon": ""},
        {"id": "v0006", "cau_hoi": "Trộm cắp tài sản năm 2017 thì bị xử lý theo Bộ luật Hình sự nào vậy?", "nhan": "BLHS Điều 173", "ngay": "01/06/2017", "loai": "noi_dung", "tra_loi": "", "nguon": ""},
        {"id": "v0007", "cau_hoi": "Một câu hỏi phân tích rất dài với rất nhiều Điều luật được trích dẫn trong câu trả lời?", "nhan": "; ".join(f"BLDS Điều {i}" for i in range(1, 12)), "ngay": "", "loai": "noi_dung", "tra_loi": "", "nguon": ""},
    ]
    ghi_chu = ["CẦN XEM LẠI:", "4 – Trùng nội dung câu hỏi với câu 1"]
    giu, nk = L.lam_sach(cau, ghi_chu, kho, date(2026, 1, 1))
    assert [r["id"] for r in giu] == ["v0001", "v0005"]
    assert {(i, q.split()[0]) for i, q, _ in nk} == {("v0002", "Q3"), ("v0003", "Q4"), ("v0004", "Q4"), ("v0007", "Q5"), ("v0006", "Q6")}
