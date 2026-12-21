"""B5: ngữ pháp câu dẫn -> lệnh (đặc tả 5.3, 5.4).

Mẫu theo đặc tả:
  M1 đổi tên Điều/Chương/Mục/Phần      M2 sửa đổi Điều/khoản/điểm (kể cả 'tên điều, khoản ...')
  M3 bổ sung ... vào sau ...           M4 bổ sung ... vào <nút cha>
  M5 bãi bỏ / bỏ <vị trí> (không có ngoặc kép)
  M6 thay thế cụm từ                   M7 bỏ cụm từ
Mẫu bổ sung (mở rộng, gặp trong văn bản thật):
  M3b bổ sung Điều mới không nêu Điều neo ("Bổ sung Điều 217a như sau:")
  M4b bổ sung khoản/điểm, nút cha nằm ngay trong vị trí ("Bổ sung khoản 6 Điều 2 như sau:")
  M8  bổ sung cụm từ vào trước/sau cụm từ khác
  M9  bổ sung cụm từ vào đầu/cuối một nút
  M6/M7 có ngữ cảnh: thay/bỏ cụm từ đứng trước/sau một cụm từ khác
"""
from __future__ import annotations

import re

from experiments.data_processing.b2_sua_doi.hieu_cau import vi_tri as VT

TACH_MENH_DE = re.compile(r"(?:\s+và|\s*;)\s+(?=(?:sửa đổi|bổ sung|bãi bỏ|thay thế|bỏ)\b)", re.IGNORECASE)
RE_DICH_TUONG_MINH = re.compile(
    r"\s+của Bộ luật (?:Hình sự|Dân sự|Tố tụng hình sự|Tố tụng dân sự)(?: số \d+/\d{4}/QH\d+)?"
    r"(?: đã được sửa đổi, bổ sung[^:]*?)?(?=\s+như sau:|\s*[.;:]?\s*$)", re.IGNORECASE)

M1 = re.compile(r"^Sửa đổi(?:, bổ sung)? tên (?:của )?(?P<vt>(?:Điều|Chương|Mục|Phần)\s+[0-9IVXLCa-zđ]+"
                r"(?:\s+(?:của\s+)?(?:Chương|Phần)\s+[IVXLC]+)?)(?:\s+như sau)?:?$", re.IGNORECASE)
M1B = re.compile(r"^Sửa(?: đổi)?(?:, bổ sung)? tên (?:Điều|điều)(?: này)?(?: như sau)?:?$", re.IGNORECASE)
M2 = re.compile(r"^Sửa đổi(?:, bổ sung)? (?P<vt>.+?) như sau:$", re.IGNORECASE)
M3 = re.compile(r"^Bổ sung (?P<moi>.+?) vào sau (?P<neo>.+?) như sau:$", re.IGNORECASE)
M4 = re.compile(r"^Bổ sung (?P<moi>.+?) vào (?:cuối )?(?P<cha>.+?) như sau:$", re.IGNORECASE)
M4B = re.compile(r"^Bổ sung (?P<moi>(?:các\s+)?(?:khoản|điểm)\s+[^“\"]+?) như sau:$", re.IGNORECASE)
M3B = re.compile(r"^Bổ sung (?P<moi>(?:các\s+)?(?:Điều|điều)\s+[0-9a-zđ ,và]+?) như sau:$", re.IGNORECASE)
M5 = re.compile(r"^(?:Bãi bỏ|Bỏ) (?P<vt>.+?)[.;]?$", re.IGNORECASE)

TU = r"(?:cụm từ|từ|dấu chấm phẩy|dấu chấm|dấu phẩy|dấu)"
RE_OP = re.compile(rf"(?:(?:bổ sung|thay thế|bỏ)\s+)?(?:các\s+)?{TU}\s+⟨(\d+)⟩", re.IGNORECASE)
RE_THAY = re.compile(rf"^(?:thay thế\s+)?{TU}\s+⟨(?P<a>\d+)⟩\s+(?:bằng|thành)\s+{TU}\s+⟨(?P<b>\d+)⟩(?P<rest>.*)$",
                     re.IGNORECASE)
RE_DON = re.compile(rf"^(?:(?:bổ sung|bỏ)\s+)?{TU}\s+⟨(?P<a>\d+)⟩(?P<rest>.*)$", re.IGNORECASE)
RE_TACH_DOAN = re.compile(r"(?:,\s*|\s+và\s+)(?=(?:vào\s+)?(?:sau|trước)\s)", re.IGNORECASE)
RE_DOAN = re.compile(
    rf"^\s*(?:vào\s+)?(?:(?P<ctx>sau|trước)\s+{TU}\s+⟨(?P<q>\d+)⟩)?\s*"
    r"(?:(?:vào\s+)?(?P<dc>đầu|cuối)\s+(?P<vt2>.+?)|(?:tại|ở|trong)\s+(?P<vt>.+?))?\s*$", re.IGNORECASE)


class KhongNhanDien(Exception):
    """Câu dẫn không khớp mẫu nào -> chi_dan.trang_thai = khong_nhan_dien."""


def _lenh(loai, dich, **kw) -> dict:
    d = {"loai_lenh": loai, "dich": dich, "neo": None, "cum_tu_cu": None, "cum_tu_moi": None,
         "ngu_canh": None, "noi_dung": None}
    d.update(kw)
    return d


def lam_sach_cau(cau: str) -> str:
    c = re.sub(r"\s+", " ", cau.strip())
    c = RE_DICH_TUONG_MINH.sub("", c)
    return c


def _co_ngoac(c: str) -> bool:
    return bool(re.search(r"[“\"]", c))


def phan_tich(cau: str, noi_dung: str | None, ngu_canh: dict | None) -> tuple[list[dict], str]:
    """Trả (danh sách lệnh chưa có so_hieu/ngày, mã mẫu). Ném KhongNhanDien hoặc VT.LoiViTri."""
    c = lam_sach_cau(cau)
    if _co_ngoac(c) and not c.endswith("như sau:"):
        return _phan_tich_cum_tu(c, ngu_canh)
    menh_de = TACH_MENH_DE.split(c)
    if len(menh_de) > 1:
        # "như sau:" ở cuối thuộc mệnh đề cuối; mệnh đề trước có nội dung chung
        if c.endswith("như sau:"):
            menh_de = [m if m.endswith("như sau:") else m + " như sau:" for m in menh_de]
    lenh, mau = [], []
    # Mệnh đề thiếu Điều nhận Điều của mệnh đề gần nhất bên phải: xử lý từ phải sang trái.
    ngu_canh_phai = dict(ngu_canh or {})
    ket_qua_nguoc = []
    for md in reversed(menh_de):
        l, m = _phan_tich_menh_de(md, noi_dung, ngu_canh_phai)
        ket_qua_nguoc.append((l, m))
        for x in l:
            if x["dich"] and x["dich"][0].get("so_dieu"):
                ngu_canh_phai = {**(ngu_canh or {}), "dieu": x["dich"][0]["so_dieu"]}
                break
    for l, m in reversed(ket_qua_nguoc):
        lenh += l
        mau.append(m)
    if len(menh_de) > 1:
        for l in lenh:
            l["noi_dung_chung"] = True   # nhiều mệnh đề dùng chung một nội dung trích
    return lenh, "+".join(mau)


def _phan_tich_menh_de(md: str, noi_dung: str | None, ngu_canh: dict | None) -> tuple[list[dict], str]:
    md = md.strip()
    m = M1.match(md)
    if m:
        dich = VT.phan_tich(m.group("vt"), ngu_canh)
        return [_lenh("doi_ten", dich, noi_dung=noi_dung)], "M1"
    m = M1B.match(md)
    if m:
        if not ngu_canh or not ngu_canh.get("dieu"):
            raise VT.LoiViTri(f"B02_VI_TRI_THIEU_DIEU: {md!r}")
        return [_lenh("doi_ten", [{"so_dieu": ngu_canh["dieu"], "khoan": None, "diem": None, "ten": True}],
                      noi_dung=noi_dung)], "M1"
    m = M3.match(md)
    if m:
        neo = VT.phan_tich(m.group("neo"), ngu_canh)
        nc = {**(ngu_canh or {}), **{k: v for k, v in VT.thanh_ngu_canh(neo[0]).items() if v and k != _cap(neo[0])}}
        moi = VT.phan_tich(m.group("moi"), nc)
        return [_lenh("bo_sung", moi, neo=neo[0], noi_dung=noi_dung)], "M3"
    m = M3B.match(md)
    if m:
        moi = VT.phan_tich(m.group("moi"), ngu_canh)
        if all(x.get("khoan") is None for x in moi):
            return [_lenh("bo_sung", moi, neo={"truoc_so": True}, noi_dung=noi_dung)], "M3b"
    m = M4.match(md)
    if m:
        cha = VT.phan_tich(m.group("cha"), ngu_canh)
        nc = {**(ngu_canh or {}), **{k: v for k, v in VT.thanh_ngu_canh(cha[0]).items() if v}}
        moi = VT.phan_tich(m.group("moi"), nc)
        return [_lenh("bo_sung", moi, neo={"cuoi_cua": cha[0]}, noi_dung=noi_dung)], "M4"
    m = M4B.match(md)
    if m:
        # "Bổ sung khoản 6 Điều 2 như sau:" — nút mới thêm vào cuối nút cha ghi ngay trong vị trí của nó
        moi = VT.phan_tich(m.group("moi"), ngu_canh)
        cha = {(x["so_dieu"], x["khoan"] if x.get("diem") else None) for x in moi}
        if all(x.get("khoan") for x in moi) and len(cha) == 1:
            sd, kh = cha.pop()
            return [_lenh("bo_sung", moi, neo={"cuoi_cua": {"so_dieu": sd, "khoan": kh, "diem": None}},
                          noi_dung=noi_dung)], "M4b"
    m = M2.match(md)
    if m:
        dich = VT.phan_tich(m.group("vt"), ngu_canh)
        return [_lenh("sua_doi", dich, noi_dung=noi_dung)], "M2"
    m = M5.match(md)
    if m and not _co_ngoac(md):
        dich = VT.phan_tich(m.group("vt"), ngu_canh)
        return [_lenh("bai_bo", dich)], "M5"
    raise KhongNhanDien(f"không khớp mẫu nào: {md!r}")


RE_DIEU_TRONG_CAU = re.compile(r"(?:(?:điểm\s+[a-zđ]\d*\s+)?khoản\s+\d+[a-z]?\s+)?Điều\s+\d+[a-zđ]?(?![\wđ])")


def ngu_canh_tu_cau(cau: str) -> dict | None:
    """Ngữ cảnh (Điều, khoản) cho chỉ dẫn con, lấy từ câu của chỉ dẫn cha hoặc tiêu đề khối."""
    try:
        l, _ = phan_tich(cau, None, None)
        if l and l[0]["dich"] and l[0]["dich"][0].get("so_dieu"):
            return VT.thanh_ngu_canh(l[0]["dich"][0])
    except (KhongNhanDien, VT.LoiViTri):
        pass
    t = re.sub(r"“[^”]*”|\"[^\"]*\"", " ", cau)
    m = RE_DIEU_TRONG_CAU.search(t)
    if m:
        try:
            return VT.thanh_ngu_canh(VT.phan_tich(m.group(0))[0])
        except VT.LoiViTri:
            return None
    return None


def _cap(vt: dict) -> str:
    if vt.get("diem"):
        return "diem"
    if vt.get("khoan"):
        return "khoan"
    return "dieu"


def _phan_tich_cum_tu(c: str, ngu_canh: dict | None) -> tuple[list[dict], str]:
    """M6/M7/M8/M9 với nhiều mệnh đề nối bằng ';', ',' và 'và'."""
    qs: list[str] = []

    def thay(m):
        qs.append(m.group(1) if m.group(1) is not None else m.group(2))
        return f"⟨{len(qs) - 1}⟩"

    t = re.sub(r"“([^”]*)”|\"([^\"]*)\"", thay, c)
    t = t.strip().rstrip(".;")
    m = re.match(r"^(Bổ sung|Thay thế|Bỏ)\s+", t, re.IGNORECASE)
    if not m:
        raise KhongNhanDien(f"câu cụm từ không bắt đầu bằng Bổ sung/Thay thế/Bỏ: {c!r}")
    dong_tu = m.group(1).lower()
    phan_con = t[m.end():]
    # Tách các thao tác: mỗi thao tác bắt đầu bằng (động từ)? (cụm từ|từ|dấu) ⟨n⟩ ở đầu hoặc sau ', ' 'và' ';'
    vi_tri_bat_dau = []
    for mo in RE_OP.finditer(phan_con):
        truoc = phan_con[:mo.start()]
        if mo.start() == 0 or re.search(r"(?:,|;|\bvà)\s*$", truoc):
            # không tách nếu ngay trước là 'sau'/'trước'/'bằng' (đó là ngữ cảnh, không phải thao tác)
            if not re.search(r"(?:sau|trước|bằng|thành|vào)\s*$", truoc, re.IGNORECASE):
                vi_tri_bat_dau.append(mo.start())
    if not vi_tri_bat_dau or vi_tri_bat_dau[0] != 0:
        raise KhongNhanDien(f"không tách được thao tác cụm từ: {c!r}")
    thao_tac = []
    for i, bd in enumerate(vi_tri_bat_dau):
        kt = vi_tri_bat_dau[i + 1] if i + 1 < len(vi_tri_bat_dau) else len(phan_con)
        s = re.sub(r"(?:\s*[,;]\s*|\s+và\s*)$", "", phan_con[bd:kt].strip())
        thao_tac.append(s)

    # Phân tích từng thao tác thành (loại, a, b, các đoạn)
    cac_doan = []   # (chỉ số thao tác, dict thao tác, ctx, q, dc, chuỗi vị trí|None)
    for s in thao_tac:
        m_op_dt = re.match(r"^(bổ sung|thay thế|bỏ)\s+", s, re.IGNORECASE)
        dt = m_op_dt.group(1).lower() if m_op_dt else dong_tu
        if dt == "thay thế":
            mt = RE_THAY.match(s)
            if not mt:
                raise KhongNhanDien(f"thao tác thay thế không đúng mẫu: {s!r}")
            op = {"loai": "thay_cum_tu", "a": qs[int(mt.group("a"))], "b": qs[int(mt.group("b"))]}
            rest = mt.group("rest")
        else:
            md = RE_DON.match(s)
            if not md:
                raise KhongNhanDien(f"thao tác cụm từ không đúng mẫu: {s!r}")
            op = {"loai": "bo_sung_cum_tu" if dt == "bổ sung" else "bo_cum_tu", "a": qs[int(md.group("a"))], "b": None}
            rest = md.group("rest")
        doan_s = RE_TACH_DOAN.split(rest.strip()) if rest.strip() else [""]
        for ds in doan_s:
            mm = RE_DOAN.match(ds)
            if not mm:
                raise KhongNhanDien(f"không đọc được đoạn {ds!r} trong {s!r}")
            ctx = mm.group("ctx")
            q = qs[int(mm.group("q"))] if mm.group("q") is not None else None
            vt = mm.group("vt2") or mm.group("vt")
            cac_doan.append((op, ctx.lower() if ctx else None, q, (mm.group("dc") or "").lower() or None, vt))

    # Vị trí: phân tích thô từng đoạn, kế thừa từ phải sang trái trên toàn câu.
    tho_moi_doan: list[list[dict] | None] = []
    for (_, _, _, _, vt) in cac_doan:
        if vt is None:
            tho_moi_doan.append(None)
            continue
        if VT.RE_TOAN_BO_LUAT.match(vt.strip()):
            tho_moi_doan.append([{"toan_bo": True}])
            continue
        tho_moi_doan.append(VT.phan_tich_tho(vt))
    # Đoạn không có vị trí nhận nguyên vị trí của đoạn gần nhất bên phải.
    for i in range(len(tho_moi_doan) - 1, -1, -1):
        if tho_moi_doan[i] is None:
            j = next((k for k in range(i + 1, len(tho_moi_doan)) if tho_moi_doan[k] is not None), None)
            if j is None:
                raise VT.LoiViTri(f"B02_VI_TRI_THIEU_DIEU: thao tác không có vị trí trong {c!r}")
            tho_moi_doan[i] = [dict(x) for x in tho_moi_doan[j]]
    phang, ranh_gioi = [], []
    for tho in tho_moi_doan:
        ranh_gioi.append((len(phang), len(phang) + len(tho)))
        phang += tho
    day_du = VT.ke_thua([x for x in phang if not x.get("toan_bo")], ngu_canh)
    it = iter(day_du)
    phang = [x if x.get("toan_bo") else next(it) for x in phang]

    lenh = []
    mau = set()
    for (op, ctx, q, dc, _), (a, b) in zip(cac_doan, ranh_gioi):
        dich = []
        for x in phang[a:b]:
            if x.get("toan_bo"):
                dich.append({"toan_bo": True, "so_dieu": None, "khoan": None, "diem": None})
                continue
            if x.get("dieu") is None and x.get("chuong") is None:
                raise VT.LoiViTri(f"B02_VI_TRI_THIEU_DIEU: {c!r}")
            dich.append(VT.chuan(x))
        if op["loai"] == "bo_sung_cum_tu":
            if dc:
                nc = {"vi_tri": dc, "cum_tu": None}
                mau.add("M9")
            elif ctx:
                nc = {"vi_tri": ctx, "cum_tu": q}
                mau.add("M8")
            else:
                raise KhongNhanDien(f"bổ sung cụm từ nhưng không rõ vào đâu: {c!r}")
            lenh.append(_lenh("bo_sung_cum_tu", dich, cum_tu_moi=op["a"], ngu_canh=nc))
        else:
            nc = {"vi_tri": ctx, "cum_tu": q} if ctx else None
            if op["loai"] == "thay_cum_tu":
                mau.add("M6" + ("b" if nc else ""))
                lenh.append(_lenh("thay_cum_tu", dich, cum_tu_cu=op["a"], cum_tu_moi=op["b"], ngu_canh=nc))
            else:
                mau.add("M7" + ("b" if nc else ""))
                lenh.append(_lenh("bo_cum_tu", dich, cum_tu_cu=op["a"], cum_tu_moi="", ngu_canh=nc))
    return lenh, "+".join(sorted(mau))
