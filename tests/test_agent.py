"""Ứng dụng chat: tài khoản, phiên đăng nhập, hội thoại lưu trong SQLite. Agent thật được thay bằng agent giả."""
import secrets

import pytest
from fastapi.testclient import TestClient

from agent import db, lawyer
from agent.tools import document
from agent.web.app import app


class LuatSuGia:
    da_quen = []

    def tra_loi(self, hoi_thoai, cau_hoi, truoc=None):
        yield {"loai": "cong_cu", "ten": "tim_dieu_luat", "dau_vao": {"cau_hoi": cau_hoi}}
        yield {"loai": "ket_qua", "ten": "tim_dieu_luat", "loi": False}
        yield {"loai": "tra_loi", "noi_dung": f"Trả lời cho: {cau_hoi} (đã có {len(truoc)} tin)"}

    def quen(self, hoi_thoai):
        self.da_quen.append(hoi_thoai)


@pytest.fixture
def may(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DUONG_DAN", tmp_path / "app.db")
    monkeypatch.setattr(document, "DATA", tmp_path)
    monkeypatch.setattr(lawyer, "luat_su", lambda: LuatSuGia())
    return lambda: TestClient(app)


def tai_khoan(ten):
    return {"ten": ten, "mat_khau": secrets.token_urlsafe(12)}


def hoi(c, cau, hoi_thoai=None):
    r = c.post("/api/chat", json={"hoi_thoai": hoi_thoai, "cau_hoi": cau})
    assert r.status_code == 200
    return [__import__("json").loads(d) for d in r.text.splitlines()]


def test_chua_dang_nhap_thi_khong_dung_duoc(may):
    c = may()
    assert c.get("/api/toi").status_code == 401
    assert c.get("/api/hoi-thoai").status_code == 401
    assert c.post("/api/chat", json={"cau_hoi": "xin chào"}).status_code == 401


def test_dang_ky_dang_nhap_dang_xuat(may):
    c, tk = may(), tai_khoan("an_nguyen")
    assert c.post("/api/dang-ky", json=tk).status_code == 200
    assert c.get("/api/toi").json() == {"ten": "an_nguyen"}
    assert c.post("/api/dang-ky", json=tk).status_code == 409                                  # trùng tên
    assert c.post("/api/dang-ky", json={"ten": "binh", "mat_khau": "ngan"}).status_code == 400  # mật khẩu ngắn
    assert c.post("/api/dang-ky", json={"ten": "a b", "mat_khau": tk["mat_khau"]}).status_code == 400
    c.post("/api/dang-xuat")
    assert c.get("/api/toi").status_code == 401
    assert c.post("/api/dang-nhap", json=tk | {"mat_khau": tk["mat_khau"] + "x"}).status_code == 401
    assert c.post("/api/dang-nhap", json=tk).status_code == 200
    assert c.get("/api/toi").status_code == 200
    with db.ket_noi() as kn:
        mat_khau_luu = kn.execute("select mat_khau from nguoi_dung").fetchone()[0]
    assert tk["mat_khau"].encode() not in mat_khau_luu                                         # chỉ lưu bản băm


def test_doi_mat_khau(may):
    c, khac, tk = may(), may(), tai_khoan("an_nguyen")
    c.post("/api/dang-ky", json=tk)
    khac.post("/api/dang-nhap", json=tk)                                                       # cùng người, máy khác
    moi = secrets.token_urlsafe(12)
    assert c.post("/api/doi-mat-khau", json={"mat_khau_cu": "sai" + moi, "mat_khau_moi": moi}).status_code == 401
    assert c.post("/api/doi-mat-khau", json={"mat_khau_cu": tk["mat_khau"], "mat_khau_moi": "ngan"}).status_code == 400
    assert c.post("/api/doi-mat-khau", json={"mat_khau_cu": tk["mat_khau"], "mat_khau_moi": moi}).status_code == 200
    assert c.get("/api/toi").status_code == 200                                                # máy vừa đổi vẫn đăng nhập
    assert khac.get("/api/toi").status_code == 401                                             # máy khác bị đăng xuất
    assert khac.post("/api/dang-nhap", json=tk).status_code == 401                             # mật khẩu cũ hết dùng được
    assert khac.post("/api/dang-nhap", json=tk | {"mat_khau": moi}).status_code == 200


def test_hoi_thoai_duoc_luu_va_mo_lai(may):
    c = may()
    c.post("/api/dang-ky", json=tai_khoan("an_nguyen"))
    su = hoi(c, "Trộm xe máy thì bị xử thế nào?")
    id_ = su[0]["id"]
    assert su[0]["loai"] == "hoi_thoai" and su[-1]["loai"] == "tra_loi"
    hoi(c, "Em tôi 17 tuổi", id_)
    assert [h["tieu_de"] for h in c.get("/api/hoi-thoai").json()] == ["Trộm xe máy thì bị xử thế nào?"]
    tin = c.get(f"/api/hoi-thoai/{id_}").json()
    assert [t["vai"] for t in tin] == ["nguoi", "luat_su", "nguoi", "luat_su"]
    assert [s["loai"] for s in tin[1]["noi_dung"]] == ["cong_cu", "tra_loi"]                   # kết quả không lỗi thì không lưu

    su = hoi(c, "Còn bồi thường thì sao?", id_)
    assert "(đã có 4 tin)" in su[-1]["noi_dung"]                                               # agent được nhắc 4 tin cũ

    assert c.delete(f"/api/hoi-thoai/{id_}").status_code == 200
    assert LuatSuGia.da_quen[-1] == id_                                                        # trí nhớ của agent cũng bị xóa
    assert c.get("/api/hoi-thoai").json() == []


def test_khong_xem_duoc_hoi_thoai_cua_nguoi_khac(may):
    an, binh = may(), may()
    an.post("/api/dang-ky", json=tai_khoan("an_nguyen"))
    binh.post("/api/dang-ky", json=tai_khoan("binh_tran"))
    id_ = hoi(an, "Chuyện riêng của An")[0]["id"]
    assert binh.get("/api/hoi-thoai").json() == []
    assert binh.get(f"/api/hoi-thoai/{id_}").status_code == 404
    assert binh.delete(f"/api/hoi-thoai/{id_}").status_code == 404
    assert binh.post("/api/chat", json={"hoi_thoai": id_, "cau_hoi": "xem trộm"}).status_code == 404
    assert len(an.get(f"/api/hoi-thoai/{id_}").json()) == 2


def test_chi_chu_hoi_thoai_tai_duoc_file_word(may, monkeypatch):
    an, binh = may(), may()
    an.post("/api/dang-ky", json=tai_khoan("an_nguyen"))
    binh.post("/api/dang-ky", json=tai_khoan("binh_tran"))
    file = document.soan_van_ban.invoke({"tieu_de": "Đơn khởi kiện", "noi_dung": "# Kính gửi\nTòa án nhân dân"})
    monkeypatch.setattr(LuatSuGia, "tra_loi", lambda self, *a: iter([{"loai": "file", "duong_dan": file["duong_dan_tai"]}]))
    assert an.get(file["duong_dan_tai"]).status_code == 404                                    # chưa nằm trong hội thoại nào
    hoi(an, "Soạn đơn giúp tôi")
    assert an.get(file["duong_dan_tai"]).content[:2] == b"PK"                                  # .docx là một file zip
    assert binh.get(file["duong_dan_tai"]).status_code == 404
    assert an.get("/tai/app.db").status_code == 404                                            # file khác trong data/ thì không
