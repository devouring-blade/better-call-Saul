"""Pipeline E: đối chiếu tầng 1 với văn bản hợp nhất (đặc tả 6.4, báo cáo thiết kế 9.3).

  python -m lawdata.benchmark.doi_chieu_vbhn --so-hieu 135/VBHN-VPQH
  python -m lawdata.benchmark.doi_chieu_vbhn --tat-ca

Kết quả mỗi Điều: khop | khop_bai_bo | khop_bien_tap | lech_ban_goc | lech_van_ban_sua_doi | lech
                  | khong_tuong_ung | thieu_o_tang_1 | thua_o_tang_1.
  khong_tuong_ung: VBHN gộp một tập văn bản không liên tiếp theo thời gian (ví dụ có 59/2024 nhưng chưa có
                99/2025 dù 99/2025 hiệu lực trước) nên tầng 1 không có phiên bản tương ứng để so.
  khop_bien_tap: chỉ khác viết hoa / vị trí dấu thanh / dấu câu cuối dòng (VBHN chuẩn hóa trình bày).
  lech_ban_goc / lech_van_ban_sua_doi / lech: phân loại bằng truy nguồn từng dòng (xem TruyNguon).
Kết quả từng Điều (kèm nguyên văn hai bên khi không khớp) lưu ở van_ban_hop_nhat.ket_qua; xem ở trang /benchmark.
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from lawdata import config, db
from lawdata.parsing.cay_dieu import RE_CHUONG, RE_PHAN, khoa_so, phan_tich_van_ban, tuan_tu_hoa
from lawdata.parsing.chuan_hoa import bo_chu_thich, chuan_hoa_so_sanh, khoa_bien_tap
from lawdata.parsing.doc_file import doc_dong

NGAY = r"(?P<d>\d{1,2}) tháng (?P<m>\d{1,2}) năm (?P<y>\d{4})"
# Tên luật có thể chứa dấu phẩy ("Luật Phòng, chống bạo lực gia đình số 13/2022/QH15") -> lấy cụm "số …/QH" đầu tiên.
DS_HN = re.compile(rf"^(?:\d+\.\s*|-\s*)?(?:(?:được sửa đổi, bổ sung bởi|và)\s+)?(?:Bộ luật|Luật).*?số (?P<so>\d+/\d{{4}}/QH\d+).*?"
                   rf"có hiệu lực (?:thi hành )?(?:kể )?từ ngày {NGAY}")
RE_KET_THUC = re.compile(r"^(?:VĂN PHÒNG QUỐC HỘI|XÁC THỰC VĂN BẢN HỢP NHẤT|Nơi nhận:?|\[1\]\s)")
RE_BAI_BO = re.compile(r"^\(?\s*(?:được|đã được|đã bị|bị)\s+bãi bỏ\s*\)?\.?$", re.IGNORECASE)
RE_NGAY_KY = re.compile(rf"Hà Nội, ngày {NGAY}")
RE_GIU_CHO = re.compile(r"^(?:\d+[a-z]?\.|[a-zđ]\d*\))\s*\(\s*(?:được|đã được)\s+bãi bỏ\s*\)\.?$", re.IGNORECASE)
RE_DIEU_THO = re.compile(r"^Điều\s+(\d+[a-zđ]?)\s*(?:\[\d+\])?\s*\.")


class LoiVBHN(Exception):
    pass


def _ngay(m) -> date:
    return date(int(m.group("y")), int(m.group("m")), int(m.group("d")))


def danh_dau_chu_thich_dinh(tho: list[str]) -> list[str] | None:
    """VBHN chuyển từ .doc cũ: số chú thích là chữ thường dính vào chữ ("năm 20181", "trọng10", "d)3"), phần nội dung
    chú thích nằm cuối văn bản dạng "1 Khoản này được sửa đổi…". Đánh dấu lại thành "[n]" theo đúng thứ tự 1, 2, 3…
    Trả None nếu không nhận ra cấu trúc hoặc không tìm đủ mọi số theo thứ tự (khi đó giữ nguyên, không đoán)."""
    # phần nội dung chú thích: dãy dòng "1 …", "2 …", … liên tiếp ở cuối văn bản
    def dai(i: int) -> int:
        """Số chú thích liên tiếp 1, 2, 3… bắt đầu ở dòng i (một chú thích có thể dài nhiều dòng)."""
        n = 0
        for s in tho[i:]:
            if re.match(rf"^{n + 1}\s+\S", s):
                n += 1
        return n
    ung_vien = [(dai(i), i) for i, s in enumerate(tho) if re.match(r"^1\s+\S", s)]
    n_chu_thich, bd = max(ung_vien, default=(0, None))
    if bd is None or n_chu_thich < 10:  # danh sách dài nhất mới là phần chú thích
        return None
    than = "\n".join(tho[:bd])

    def tim(n: int, tu: int, sat: bool = False):
        # số n dính liền sau chữ / dấu đóng ngoặc / % / năm 4 chữ số; sau nó là khoảng trắng, dấu câu, hết dòng
        # hoặc số chú thích kế tiếp (nhiều chú thích liền nhau: "đường bộ267268269").
        sau = rf"(?=[\s,.;:)”\"]|$|{n + 1})"
        if sat:  # ngay sát sau số chú thích trước
            m0 = re.compile(rf"{n}{sau}").match(than, tu)
            if m0:
                return m0
        rx = re.compile(rf"(?:(?<=[^\W\d_])|(?<=[)\]”’'\"%.,;:])|(?<=\b(?:19|20)\d\d)){n}{sau}"
                        rf"|(?<=[^\W\d_] ){n}(?=\n|$)")  # tiêu đề Điều: "…đường sắt 274" (cách 1 dấu, cuối dòng)
        for m0 in rx.finditer(than, tu):
            if than[max(0, m0.start() - 2):m0.start()] in ("(m", " m") and n in (2, 3):
                continue  # "(m2)", "m3" là đơn vị đo, không phải chú thích
            return m0
        return None

    out, vt, mat, vua = [], 0, [], False
    for n in range(1, n_chu_thich + 1):
        m = tim(n, vt, sat=vua)
        sau = tim(n + 1, vt) if n < n_chu_thich else None
        if m is None or (sau is not None and sau.start() < m.start()):
            mat.append(n)  # ký hiệu n bị mất trong thân văn bản (file nguồn): bỏ qua, không đoán vị trí
            vua = False
            continue
        out.append(than[vt:m.start()] + f"[{n}]")
        vt, vua = m.end(), True
    out.append(than[vt:])
    da = "".join(out)
    # Lượt 2: ký hiệu ở vị trí lạ ("lãng phí 170 từ", "Điều 134403"). Chỉ tìm giữa [n-1] và [n+1],
    # và chỉ nhận khi trong khoảng đó có ĐÚNG MỘT chỗ khớp; không có / nhiều chỗ -> coi như mất.
    con_mat = []
    for n in mat:
        a = da.find(f"[{n - 1}]") + len(f"[{n - 1}]") if n > 1 else 0
        b = da.find(f"[{n + 1}]") if n < n_chu_thich else len(da)
        if a < 0 or b < 0 or b < a:
            con_mat.append(n)
            continue
        ung = [m for m in re.finditer(rf"{n}(?=[\s,.;:)”\"]|$)", da[a:b])  # bỏ số hiệu "Điều 403", "khoản 2"…
               if not re.search(r"(?:Điều|khoản|điểm|Chương|Mục|Phần)\s$", da[a:b][max(0, m.start() - 8):m.start()])]
        if len(ung) != 1:
            con_mat.append(n)
            continue
        k = a + ung[0].start()
        da = da[:k] + f"[{n}]" + da[k + len(str(n)):]
    danh_dau_chu_thich_dinh.mat = con_mat  # ký hiệu bị mất hẳn trong file nguồn (để báo cáo)
    if len(con_mat) > 5:  # quá nhiều ký hiệu không định vị được: không tin cách đánh dấu này
        return None
    duoi, cho = [], 1
    for s in tho[bd:]:
        if re.match(rf"^{cho}\s+\S", s):
            s, cho = re.sub(r"^(\d+)\s+", r"[\1] ", s, count=1), cho + 1
        duoi.append(s)
    return da.split("\n") + duoi


def doc_vbhn(path: Path, cfg_bo_luat: str = "") -> dict:
    tho = doc_dong(path)  # còn ký hiệu chú thích [n]
    if not any(re.search(r"\[\d+\]", s) for s in tho):
        tho = danh_dau_chu_thich_dinh(tho) or tho
    kt = next((i for i, s in enumerate(tho) if re.match(r"^\[1\]\s", s)), len(tho))
    phan_dau_cuoi = tho[:kt]
    ds = []
    for s in phan_dau_cuoi[:40]:
        m = DS_HN.match(bo_chu_thich(s))
        if m and m.group("so") != cfg_bo_luat:
            ds.append({"so_hieu": m.group("so"), "ngay_hieu_luc": _ngay(m).isoformat()})
    ngay_ky = None
    for s in phan_dau_cuoi:
        m = RE_NGAY_KY.search(s)
        if m:
            ngay_ky = _ngay(m)
    # Dòng nào trong VBHN mang ký hiệu chú thích (tức đã bị một văn bản sửa đổi tác động)
    dong_co_chu_thich = {chuan_hoa_so_sanh(s) for s in phan_dau_cuoi if re.search(r"\[\d+\]", s)}
    co_chu_thich, hien = {}, None
    for s in phan_dau_cuoi:
        m = RE_DIEU_THO.match(s)
        if m:
            hien = m.group(1)
            co_chu_thich.setdefault(hien, False)
        if hien and re.search(r"\[\d+\]", s):
            co_chu_thich[hien] = True
    dong = [x for x in (bo_chu_thich(s) for s in phan_dau_cuoi) if x]
    bd = next((i for i, s in enumerate(dong) if RE_PHAN.match(s) or RE_CHUONG.match(s)), None)
    if bd is None:
        raise LoiVBHN("không tìm thấy Phần/Chương đầu tiên trong VBHN")
    ket = next((i for i in range(bd, len(dong)) if RE_KET_THUC.match(dong[i])), len(dong))
    cac_dieu = phan_tich_van_ban(dong[bd:ket], bd)
    return {"ds_hop_nhat": ds, "ngay_ky": ngay_ky, "dong": dong, "cac_dieu": cac_dieu, "co_chu_thich": co_chu_thich,
            "dong_co_chu_thich": dong_co_chu_thich}


def phien_ban_theo_tap(conn, bo_luat: str, tap: set[str]) -> tuple[dict, dict]:
    """Phiên bản của mỗi Điều khi CHỈ áp các văn bản trong tập hợp nhất.

    Đi dọc chuỗi phiên bản của từng Điều theo valid_from; dừng ở phiên bản đầu tiên do một văn bản
    ngoài tập tạo ra. (So 'tại ngày mốc' sai khi VBHN liệt kê văn bản hiệu lực muộn nhưng chưa gồm
    văn bản khác hiệu lực sớm hơn, ví dụ VBHN 11/2025 của BLHS chưa gồm Luật 86/2025.)
    Trả (Điều còn hiệu lực -> dòng, Điều đã bãi bỏ -> dòng cuối)."""
    tap = set(tap) | {bo_luat}
    con, bo, cat = {}, {}, set()
    rows = conn.execute("SELECT * FROM dieu_luat WHERE so_hieu=%s ORDER BY so_dieu, valid_from, valid_to NULLS LAST",
                        (bo_luat,)).fetchall()
    theo_dieu: dict[str, list] = {}
    for r in rows:
        theo_dieu.setdefault(r["so_dieu"], []).append(r)
    for sd, ds in theo_dieu.items():
        cuoi = None
        for i, r in enumerate(ds):
            if all(l.get("so_hieu") in tap for l in r["nguon_thay_doi"]):
                cuoi = r
            else:
                # bị cắt: nếu phiên bản sau đó lại có văn bản thuộc tập -> VBHN không tương ứng tầng 1
                if any(l.get("so_hieu") in tap - {bo_luat} for x in ds[i:] for l in x["nguon_thay_doi"]):
                    cat.add(sd)
                break
        if cuoi is None:
            continue
        lk = cuoi["lenh_ket_thuc"]
        if lk and lk.get("loai_lenh") == "bai_bo" and lk.get("so_hieu") in tap:
            bo[sd] = cuoi
        else:
            con[sd] = cuoi
    return con, bo, cat


_RE_KY_HIEU = re.compile(r"^(?:\d+[a-z]?\.|[a-zđ]\d*\))\s*")
LECH = ("lech", "lech_van_ban_sua_doi", "lech_ban_goc")
FILE_DA_XEM = Path(__file__).resolve().parent / "doi_chieu_da_xem.yaml"


def doc_da_xem() -> dict:
    """(bộ luật, số Điều) -> kết luận đã xem trực tiếp (doi_chieu_da_xem.yaml)."""
    import yaml
    if not FILE_DA_XEM.exists():
        return {}
    with open(FILE_DA_XEM, encoding="utf-8") as f:
        return {(x["bo_luat"], str(x["dieu"])): x for x in yaml.safe_load(f) or []}


class TruyNguon:
    """Phân loại một Điều lệch bằng cách truy nguồn từng dòng khác nhau (không dựa vào chú thích của VBHN,
    vì khi cả Điều bị thay VBHN chỉ đặt chú thích ở tiêu đề).

      lech                    tầng 1 thiếu một dòng mà văn bản nguồn có, hoặc có dòng không truy được về nguồn,
                              hoặc VBHN đã sửa (có chú thích) một dòng mà tầng 1 vẫn giữ chữ gốc  -> nghi lỗi hệ thống
      lech_van_ban_sua_doi    dòng khác của tầng 1 nằm nguyên văn trong luật sửa đổi đã tạo ra nó: hệ thống chép đúng
                              file luật, VBHN ghi khác -> cần tra bản Công báo của luật sửa đổi
      lech_ban_goc            dòng khác của tầng 1 là chữ của bản gốc 2015 chưa từng bị sửa -> khác biệt ở file bản gốc
    """

    def __init__(self, conn, bo_luat: str):
        self.conn, self.bo_luat = conn, bo_luat
        self._van_ban: dict[str, str] = {}
        self._goc: dict[str, set[str]] = {}

    def _toan_van(self, so_hieu: str) -> str:
        if so_hieu not in self._van_ban:
            r = self.conn.execute("SELECT toan_van FROM van_ban_sua_doi WHERE so_hieu=%s UNION ALL "
                                  "SELECT toan_van FROM bo_luat WHERE so_hieu=%s", (so_hieu, so_hieu)).fetchone()
            self._van_ban[so_hieu] = chuan_hoa_so_sanh(bo_chu_thich(r["toan_van"])) if r else ""
        return self._van_ban[so_hieu]

    def _dong_goc(self, sd: str) -> set[str]:
        if sd not in self._goc:
            r = self.conn.execute("SELECT tieu_de, noi_dung FROM dieu_luat WHERE so_hieu=%s AND so_dieu=%s AND loai='goc'",
                                  (self.bo_luat, sd)).fetchone()
            self._goc[sd] = set(chuan_hoa_so_sanh(r["noi_dung"]).split("\n")) | {chuan_hoa_so_sanh(r["tieu_de"])} if r else set()
        return self._goc[sd]

    def _luat_tao_ra(self, sd: str, t: dict) -> list[str]:
        """Mọi luật sửa đổi đã tác động lên Điều này tính đến phiên bản t."""
        rows = self.conn.execute("SELECT nguon_thay_doi FROM dieu_luat WHERE so_hieu=%s AND so_dieu=%s AND valid_from<=%s",
                                 (self.bo_luat, sd, t["valid_from"])).fetchall()
        return sorted({l["so_hieu"] for r in rows for l in r["nguon_thay_doi"] if l.get("loai_lenh") != "ban_goc"})

    def _trong_luat(self, dong: str, luat: list[str]) -> bool:
        x = _RE_KY_HIEU.sub("", dong).strip()
        return bool(x) and any(x in self._toan_van(s) for s in luat)

    def phan_loai(self, sd, t, c, a, td_c, td_a, dong_co_chu_thich) -> str:
        goc, luat = self._dong_goc(sd), self._luat_tao_ra(sd, t)
        nguon_ca = luat + [self.bo_luat]
        muc = 0  # 1 = lech_ban_goc, 2 = lech_van_ban_sua_doi, 3 = lech
        t1, vb = c.split("\n"), a.split("\n")
        if td_c != td_a:
            t1, vb = [td_c] + t1, [td_a] + vb
        sm = difflib.SequenceMatcher(None, t1, vb, autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal":
                continue
            dong_t1, dong_vb = t1[i1:i2], vb[j1:j2]
            if khoa_bien_tap("\n".join(dong_t1)) == khoa_bien_tap("\n".join(dong_vb)):
                continue  # cụm này chỉ khác viết hoa / dấu thanh / i-y / dấu câu cuối
            if op == "insert":
                # VBHN có thêm dòng: nếu nguồn có dòng đó thì tầng 1 đã làm mất nội dung
                muc = max(muc, 3 if any(self._trong_luat(x, nguon_ca) for x in dong_vb) else 1)
                continue
            for x in dong_t1:
                if x in goc:
                    da_sua = any(y in dong_co_chu_thich for y in dong_vb)
                    muc = max(muc, 3 if da_sua and luat else 1)
                elif self._trong_luat(x, luat):
                    muc = max(muc, 2)
                else:
                    muc = 3
        return {0: "khop_bien_tap", 1: "lech_ban_goc", 2: "lech_van_ban_sua_doi", 3: "lech"}[muc]


def nho_sua_theo_vbhn(bo_luat: str, sd: str, nguon: list[str], tieu_de: str, noi_dung: str,
                      td_a: str, a: str, ds_sua: list[dict]) -> list[str]:
    """Điều đang khớp có khớp NHỜ một chỗ sửa file nguồn chỉ căn cứ vào VBHN không?

    Hoàn lại từng chỗ sửa áp được cho Điều này (chữ đúng -> chữ sai trong bản kho) rồi so lại với VBHN.
    Trả danh sách mô tả các chỗ sửa mà khi hoàn lại thì Điều không còn khớp nội dung (rỗng = khớp độc lập)."""
    out = []
    for x in ds_sua:
        ap_duoc = (x["so_hieu"] == bo_luat and x["dieu"] == sd) or (x["so_hieu"] in nguon and x["dieu"] in (None, sd))
        if not ap_duoc or x["dung"] not in tieu_de + "\n" + noi_dung:
            continue
        td = tieu_de.replace(x["dung"], x["sai"], x["so_lan"])
        nd = noi_dung.replace(x["dung"], x["sai"], x["so_lan"])
        c, td_c = chuan_hoa_so_sanh(nd), chuan_hoa_so_sanh(td)
        if khoa_bien_tap(a) != khoa_bien_tap(c) or khoa_bien_tap(td_a) != khoa_bien_tap(td_c):
            out.append(f"{x['so_hieu']}: “{x['sai']}” → “{x['dung']}”")
    return out


def _la_bai_bo(tieu_de: str, noi_dung: str) -> bool:
    return bool(RE_BAI_BO.match(tieu_de.strip()) or (noi_dung.strip() and RE_BAI_BO.match(noi_dung.strip())))


def doi_chieu(conn, cfg: dict) -> dict:
    so_hieu = cfg["so_hieu"]
    path = config.duong_dan(cfg["file"])
    if path.suffix.lower() != ".docx":
        raise LoiVBHN("VBHN chỉ nhận file DOCX")
    vb = doc_vbhn(path, cfg["bo_luat"])
    if len(vb["ds_hop_nhat"]) < 1:
        raise LoiVBHN("E_VBHN01_DANH_SACH: không đọc được danh sách văn bản được hợp nhất")
    bo_luat = cfg["bo_luat"]
    chua = []
    for x in vb["ds_hop_nhat"]:
        r = conn.execute("SELECT trang_thai_xu_ly FROM van_ban_sua_doi WHERE so_hieu=%s", (x["so_hieu"],)).fetchone()
        if not r or r["trang_thai_xu_ly"] != "da_xu_ly":
            chua.append(f"{x['so_hieu']} ({r['trang_thai_xu_ly'] if r else 'chưa nạp'})")
    if chua:
        raise LoiVBHN("E_VBHN02_CHUA_XU_LY: các văn bản được hợp nhất chưa xử lý xong: " + ", ".join(chua))
    moc = max(date.fromisoformat(x["ngay_hieu_luc"]) for x in vb["ds_hop_nhat"])
    tang1, bai_bo_truoc, bi_cat = phien_ban_theo_tap(conn, bo_luat, {x["so_hieu"] for x in vb["ds_hop_nhat"]})

    nguon = TruyNguon(conn, bo_luat)
    from lawdata.benchmark.sua_chinh_ta import sua_chi_theo_vbhn
    ds_sua = sua_chi_theo_vbhn()
    vbhn = {}
    for x in vb["cac_dieu"]:
        vbhn.setdefault(x.dieu.so, x.dieu)  # VBHN có thể lặp Điều (ví dụ Điều 426): lấy lần đầu

    def _ban(sd, td, nd):
        return f"Điều {sd}. {td}\n{nd}".rstrip()

    hang = []
    for sd in sorted(set(vbhn) | set(tang1) | set(bai_bo_truoc), key=khoa_so):
        d, t, b = vbhn.get(sd), tang1.get(sd), bai_bo_truoc.get(sd)
        r = t or b
        h = {"so_dieu": sd, "hash_tang_1": r["hash"] if r else ""}
        if r:  # phiên bản kho đem so: ngày bắt đầu hiệu lực, các luật sửa đổi đã tạo ra nó
            h["tu_ngay"] = r["valid_from"].isoformat()
            h["nguon"] = sorted({l["so_hieu"] for l in r["nguon_thay_doi"] if l.get("loai_lenh") != "ban_goc"})
        nd_vbhn = tuan_tu_hoa(d) if d else ""
        ban_vbhn = _ban(sd, chuan_hoa_so_sanh(d.tieu_de), chuan_hoa_so_sanh(nd_vbhn)) if d else ""
        ban_kho = _ban(sd, chuan_hoa_so_sanh(r["tieu_de"]), chuan_hoa_so_sanh(r["noi_dung"])) if r else ""
        if d is not None and _la_bai_bo(d.tieu_de, nd_vbhn):
            kq = "khop_bai_bo" if (b is not None and t is None) else ("lech" if t is not None else "thieu_o_tang_1")
        elif d is None:
            kq = "khop_bai_bo" if b is not None else "thua_o_tang_1"
        elif t is None:
            kq = "thieu_o_tang_1"
        else:
            # Dòng giữ chỗ "đ) (được bãi bỏ)" của VBHN tương ứng nút đã xóa ở tầng 1 (không đánh số lại).
            nd_vbhn = "\n".join(x for x in nd_vbhn.split("\n") if not RE_GIU_CHO.match(x.strip()))
            a = chuan_hoa_so_sanh(nd_vbhn)
            c = chuan_hoa_so_sanh(t["noi_dung"])
            td_a, td_c = chuan_hoa_so_sanh(d.tieu_de), chuan_hoa_so_sanh(t["tieu_de"])
            ban_vbhn = _ban(sd, td_a, a)
            if a == c and td_a == td_c:
                kq = "khop"
            elif khoa_bien_tap(a) == khoa_bien_tap(c) and khoa_bien_tap(td_a) == khoa_bien_tap(td_c):
                kq = "khop_bien_tap"
            elif sd in bi_cat:
                kq = "khong_tuong_ung"
            else:
                kq = nguon.phan_loai(sd, t, c, a, td_c, td_a, vb["dong_co_chu_thich"])
            if kq in ("khop", "khop_bien_tap"):
                nho = nho_sua_theo_vbhn(bo_luat, sd, h.get("nguon", []), t["tieu_de"], t["noi_dung"], td_a, a, ds_sua)
                if nho:
                    h["nho_sua_theo_vbhn"] = nho
        h["ket_qua"] = kq
        if kq not in ("khop", "khop_bai_bo"):  # lưu nguyên văn hai bên để trang web hiện cạnh nhau
            h["kho"], h["vbhn"] = ban_kho, ban_vbhn
        hang.append(h)

    da_xem = doc_da_xem()
    for h in hang:
        x = da_xem.get((bo_luat, h["so_dieu"])) if h["ket_qua"] in LECH else None
        h["da_xem"] = f"{x['ket_luan']}: {x['ghi_chu']}" if x else ""
    tk = Counter(h["ket_qua"] for h in hang)
    chua_giai_thich = [h["so_dieu"] for h in hang if h["ket_qua"] in LECH and not h["da_xem"]]
    tong = len(hang)
    ti_le = (tk["khop"] + tk["khop_bai_bo"]) / tong if tong else 0
    ti_le_noi_dung = (tk["khop"] + tk["khop_bai_bo"] + tk["khop_bien_tap"]) / tong if tong else 0
    nho_vbhn = [h["so_dieu"] for h in hang if h.get("nho_sua_theo_vbhn")]
    ti_le_doc_lap = (tk["khop"] + tk["khop_bai_bo"] + tk["khop_bien_tap"] - len(nho_vbhn)) / tong if tong else 0
    with conn.transaction():
        conn.execute("DELETE FROM van_ban_hop_nhat WHERE so_hieu=%s", (so_hieu,))
        conn.execute(
            "INSERT INTO van_ban_hop_nhat (so_hieu, bo_luat, ngay_ky, ds_hop_nhat, moc_hop_nhat, toan_van, file_goc,"
            " ket_qua, ngay_doi_chieu) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,now())",
            (so_hieu, bo_luat, vb["ngay_ky"], db.Jsonb(vb["ds_hop_nhat"]), moc, "\n".join(vb["dong"]), path.read_bytes(),
             db.Jsonb(hang)))
    return {"so_hieu": so_hieu, "moc": moc, "thong_ke": dict(tk), "tong": tong, "ti_le": ti_le,
            "chua_giai_thich": chua_giai_thich, "ti_le_noi_dung": ti_le_noi_dung, "hang": hang,
            "nho_sua_theo_vbhn": nho_vbhn, "ti_le_doc_lap": ti_le_doc_lap}


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.benchmark.doi_chieu_vbhn", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--so-hieu")
    g.add_argument("--tat-ca", action="store_true")
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    ds = config.doc_nguon()["van_ban_hop_nhat"] if a.tat_ca else [config.tim("van_ban_hop_nhat", a.so_hieu)]
    ma = 0
    with db.ket_noi() as conn:
        for cfg in ds:
            try:
                kq = doi_chieu(conn, cfg)
            except (LoiVBHN, FileNotFoundError) as e:
                print(f"[{db.ten_db()}] {cfg['so_hieu']}: BỎ QUA - {e}")
                ma = 1
                continue
            print(f"[{db.ten_db()}] {kq['so_hieu']} (bộ luật {cfg['bo_luat']}, mốc {kq['moc']}): "
                  f"{kq['thong_ke']}\n   -> khớp tuyệt đối {kq['ti_le']:.2%}, khớp nội dung {kq['ti_le_noi_dung']:.2%}"
                  f" trên {kq['tong']} Điều; khớp không nhờ sửa nguồn theo VBHN {kq['ti_le_doc_lap']:.2%}"
                  f" (khớp nhờ sửa: {kq['nho_sua_theo_vbhn'] or 'không'})"
                  f"; lệch chưa giải thích: {len(kq['chua_giai_thich'])}"
                  f" {kq['chua_giai_thich'] or ''}. Chi tiết từng Điều: trang web Benchmark VBHN")
    return ma


if __name__ == "__main__":
    raise SystemExit(main())
