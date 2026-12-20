"""Tách bản án PDF trong raw/<loai>/ thành data/judgments.jsonl, mỗi bản án một dòng.

Ba phần: noi_dung, nhan_dinh, quyet_dinh. Điều luật chỉ rút từ phần quyết định.
Quyết định (đình chỉ, tạm đình chỉ, công nhận thỏa thuận...) không ghi ra.
Chạy lại thì bỏ qua id đã có trong data/judgments.jsonl.
"""
import json, pathlib, re, sys, unicodedata
from collections import Counter

import pymupdf

D = pathlib.Path(__file__).parent
RAW = D / "raw"
RA = D / "data" / "judgments.jsonl"

# --- đọc PDF -----------------------------------------------------------------

def doc_pdf(f):
    trang = []
    for p in pymupdf.open(f):
        dong = unicodedata.normalize("NFC", p.get_text()).split("\n")
        co_chu = [i for i, d in enumerate(dong) if d.strip()]
        # số trang đứng riêng ở đầu hoặc cuối trang
        for i in co_chu[:1] + co_chu[-1:]:
            if re.fullmatch(r"\s*(?:-\s*)?\d{1,3}(?:\s*-)?\s*", dong[i]):
                dong[i] = ""
        trang.append("\n".join(dong))
    return "\n".join(trang)


# --- tách 3 phần -------------------------------------------------------------

_TOA = r"(?:TÒA|TOÀ)[ \t]+ÁN"
H_NOI_DUNG = re.compile(r"N[ỘỌÔ]I[ \t]*DUNG[ \t]*(?:CỦA[ \t]+)?(?:VỤ[ \t]*(?:ÁN|VIỆC|KIỆN)|VIỆC[ \t]*DÂN[ \t]*SỰ)")
H_NHAN_THAY = re.compile(r"(?m)^[ \t]*NHẬN[ \t]+THẤY[ \t]*:?[ \t]*$")  # kiểu viết cũ của phần nội dung
H_NHAN_DINH = re.compile(r"NHẬN[ \t]+ĐỊNH[ \t]+(?:CỦA[ \t]+)?(?:" + _TOA + r"|HỘI[ \t]+ĐỒNG[ \t]+XÉT[ \t]+XỬ)")
H_QUYET_DINH = re.compile(r"(?m)^[ \t]*(QUY[ẾÉ]T[ \t]*ĐỊNH)[ \t]*[:.]?[ \t]*$")


def tach_phan(t):
    nd = H_NOI_DUNG.search(t) or H_NHAN_THAY.search(t)
    nh = H_NHAN_DINH.search(t, nd.end() if nd else 0)
    qds = [m for m in H_QUYET_DINH.finditer(t) if not nh or m.start() > nh.end()]
    qd = qds[-1] if qds else None
    noi_dung = t[nd.start():nh.start()].strip() if nd and nh else None
    nhan_dinh = t[nh.start():qd.start()].strip() if nh and qd else None
    quyet_dinh = t[qd.start(1):].strip() if qd else None
    return noi_dung, nhan_dinh, quyet_dinh


# --- rút Điều ----------------------------------------------------------------

# Nhiều PDF rụng chữ có dấu ("Đi u", "B uật H nh s", "Bộ luật Tố tụng dân s"), mất dấu ("Điêu", "Hinh sư")
# hoặc dính chữ ("cứĐiều", "củaBộluật"), hoặc gõ thiếu chữ ("Bộ luật tụng dân sự", "Bộ luật sự").
_LUAT = r"(?:l\s?u\s?[ậâa]?\s?t(?!\w)|(?<!\w)u[ậâ]t(?!\w)|lu[ậâ]t)"
_BL = (r"(?:(?:(?:b\s?[ộô]?|(?<!\w)ộ)\s*)?(?:l\s?u\s?[ậâa]?\s?t|u[ậâ]t)\s*|"
       r"b\s?[ộô]\s*l?u?[ậâ]?t?\s*(?=tố|h[ìi]nh|dân)|BL\s*)")
_TT = r"(?:(?:t\s?[ốôo]?\s*)?t\s?[ụu]?\s?ng|TT)\s*"
_SU = r"s(?:\s?[ựư]|(?!\w))"  # "sự", "sư", "sựnăm", "s " (rụng "ự")
_HS = rf"(?:h\s?[ìi]?\s?nh(?!\w)(?:\s*{_SU})?|h[ìi]n\s*{_SU}|HS\b)"
_DS = rf"(?:d\s?[âa]?\s?n\s*{_SU}|DS\b)"
_NQ = r"ngh\s?[ịi]?\s*quy\s?[ếêe]?\s?t"
BO = [  # thứ tự quan trọng: tố tụng trước
    ("BLTTHS", _BL + _TT + _HS + r"|BLTTHS"),
    ("BLTTDS", _BL + _TT + _DS + r"|BLTTDS"),
    ("BLHS", _BL + _HS + r"|BLHS"),
    ("BLDS", _BL + _DS + r"|BLDS"),
    # thiếu chữ "hình"/"dân": đoán theo loại án
    ("THIEU_TT", r"bộ\s*luật\s*tố\s*tụng\b(?!\s*hành)"),
    ("THIEU", r"bộ\s*luật\s*sự\b"),
    # "pháp luật kể từ", "điều luật áp dụng" không phải tên luật
    ("KHAC", r"bộ\s*luật\s+(?!này|trên|nêu)\w+|(?<!pháp )(?<!điều )" + _LUAT + r"(?!\s+(?:sư|định|này|trên|pháp))\s+\w+|"
             r"LTHADS\b|" + _NQ + r"|nghị\s*Q\b|nghị\s*định|thông\s*tư|pháp\s*lệnh|NQ\s*(?:số\s*)?\d"),
]
DOAN = {"THIEU_TT": {"hinh_su": "BLTTHS", "dan_su": "BLTTDS"}, "THIEU": {"hinh_su": "BLHS", "dan_su": "BLDS"}}
# Văn bản hay gặp, gom mọi cách viết về một tên.
TEN_CHUAN = [
    (r"(?:thi )?h(?:à|a|\s)?nh (?:án )?d(?:â|\s)?\s?n sự", "Luật Thi hành án dân sự"),
    (r"thi h(?:à|a|\s)?nh án hình sự", "Luật Thi hành án hình sự"),
    (r"(?:các )?tổ chức tín dụng", "Luật Các tổ chức tín dụng"),
    (r"đất đai", "Luật Đất đai"),
    (r"hôn nhân (?:và )?gia đình", "Luật Hôn nhân và gia đình"),
    (r"tư pháp người chưa thành niên", "Luật Tư pháp người chưa thành niên"),
]
_SO = r"\d{1,3}[a-zđ]?(?!\w|/\d)"
_NOI = r"\s*(?:[,;]|và\b|v\b|\+|&)\s*"
_CHU = r"[a-zđ](?![\w])"
# "Điều" và các dạng hỏng: "Đi u", "Đ ều", "Điêu", "ều", "u 260"
_DIEU = r"(?:[đð]\s?i\s?[ềêèe]?\s?u|đ\s?[ềê]\s?u|(?<!\w)i?\s?[ềê]u|(?<!\w)u(?=\s*\d))"
_KHOAN = r"(?:k\s?h?\s?o[ảa]?\s?n|(?<!\w)ho[ảa]n)"
_DIEM = r"(?:đ\s?i\s?[ểêe]?\s?m|đ\s?[ểê]m|(?<!\w)i?\s?ểm|(?<!\w)i\s+m)"
_DAU = r"(?:\b|(?<=cứ)|(?<=các)|(?<=\d))"  # từ khóa bị dính vào chữ đứng trước
TOKEN = re.compile(
    "|".join(f"(?P<{ten}>(?:(?<![\\w])|(?<=của)|(?<=\\d))(?:{mau}))" for ten, mau in BO) + "|"
    rf"(?P<dieu>{_DAU}{_DIEU}(?:\s+luật)?\s*(?:số\s*)?{_SO}(?:{_NOI}(?:các\s+)?(?:{_DIEU}\s*)?{_SO})*)|"
    rf"(?P<khoan>{_DAU}{_KHOAN}\s*\d{{1,2}}(?![\w/])(?:{_NOI}(?:{_KHOAN}\s*)?\d{{1,2}}(?![\w/]))*)|"
    rf"(?P<diem>{_DAU}{_DIEM}\s*{_CHU}(?:{_NOI}(?:{_DIEM}\s*)?{_CHU})*)",
    re.I,
)
# Giữa các Điều và tên bộ luật chỉ được chen chữ nối; dài hơn mức này thì coi như hai câu khác nhau.
XA_NHAT = 120
# "Điều 249 Luật số 86/2025/QH15, Luật sửa đổi ... của Bộ luật Hình sự": Điều đó vẫn là của Bộ luật.
LUAT_SUA_DOI = re.compile(r"luật\s+(?:số\s*[\w/]+,?\s*(?:luật\s+)?)?sửa\s*đổi,?\s*(?:và\s*)?bổ\s*sung\s+một\s+số\s+điều\s+của\s+(?=bộ\s*luật|BL)", re.I)


def ten_van_ban(s):
    """Tên văn bản khác luật, cắt từ chỗ bắt đầu cụm."""
    van_ban = _NQ + r"|nghị\s*Q\b|NQ|nghị\s*định|thông\s*tư|pháp\s*lệnh"
    m = re.match(r"(?:" + van_ban + r")[^;.()]{0,40}?(\d+\s*/\s*[\w/\-Đ]*\w)", s, re.I)
    if m:
        loai = re.match(van_ban, s, re.I)[0]
        if re.match(_NQ, loai, re.I):
            loai = "Nghị quyết"
        loai = {"nghịquyết": "Nghị quyết", "nghịq": "Nghị quyết", "nq": "Nghị quyết", "nghịđịnh": "Nghị định",
                "thôngtư": "Thông tư", "pháplệnh": "Pháp lệnh"}["".join(loai.lower().split())]
        so = "".join(m[1].split())
        if loai == "Nghị quyết" and so.startswith("326/"):
            so = "326/2016/UBTVQH14"
        return loai + " " + so
    if s.upper().startswith("LTHADS"):
        return "Luật Thi hành án dân sự"
    dau = " ".join(s[:60].split())
    for mau, ten in TEN_CHUAN:
        if re.match(r"(?:bộ )?luật (?:" + mau + ")", dau, re.I):
            return ten
    ten = re.split(r"[;:.()“”\"]|,?\s*(?:năm|ngày|số|quy định|được|đã|để|thì|về mức|của Ủy|của Quốc|của Hội)\b|"
                   r"\s+(?:và|,)\s*(?=điều|khoản|điểm)|,\s*(?=điều|khoản|điểm)", s, maxsplit=1, flags=re.I)[0]
    return " ".join(ten.split()[:14]).strip(" ,-")


def rut_dieu(qd, loai_an="hinh_su", bo_sot=None):
    s = " ".join((qd or "").split())
    ra, thay = [], set()
    cho = []            # (dieu, hau_to, khoan, diem) đang đợi tên bộ luật
    khoan, diem = [], []  # khoản/điểm đang đợi Điều; khoan = [(số, [điểm])]
    cuoi = 0

    def them(bo, van_ban=None):
        for so, hau_to, k, d in cho:
            x = {"bo": bo, "dieu": so, "khoan": k, "diem": d}
            if hau_to:
                x["hau_to"] = hau_to
            if bo == "KHAC":
                x["van_ban"] = van_ban
            khoa = tuple(x.values())
            if khoa not in thay:
                thay.add(khoa)
                ra.append(x)
        cho.clear()

    def bo_qua(vi_tri):  # Điều không thấy tên văn bản đi kèm
        if cho and bo_sot is not None:
            bo_sot.append(s[max(0, vi_tri - 100):vi_tri + 100])
        cho.clear()

    for m in TOKEN.finditer(s):
        loai, chu = m.lastgroup, m[0]
        if cho and m.start() - cuoi > XA_NHAT:
            bo_qua(cuoi)
        if loai == "diem":
            con_lai = re.sub(_DIEM, " ", chu, flags=re.I)
            diem += [c.lower() for c in re.findall(r"(?<![\w])[a-zđ](?![\w])", con_lai, re.I)]
        elif loai == "khoan":
            so = [int(x) for x in re.findall(r"\d+", chu)]
            khoan += [(k, diem if i == 0 else []) for i, k in enumerate(so)]
            diem = []
        elif loai == "dieu":
            ds = re.findall(r"(\d+)([a-zđ]?)(?![\w])", chu, re.I)
            for i, (so, hau_to) in enumerate(ds):
                # khoản/điểm đứng trước chỉ thuộc Điều đầu tiên của dãy
                kk = khoan if i == 0 else []
                dd = diem if i == 0 else []
                if kk:
                    for k, cac_diem in kk:
                        cho.extend((int(so), hau_to.lower(), k, d) for d in cac_diem or [None])
                else:
                    cho.extend((int(so), hau_to.lower(), None, d) for d in dd or [None])
            khoan, diem = [], []
        elif loai == "KHAC" and LUAT_SUA_DOI.match(s, m.start()) and all(x[0] > 20 for x in cho):
            pass  # để tên Bộ luật đứng ngay sau nhận các Điều đang đợi
        else:
            loai = DOAN.get(loai, {}).get(loai_an, loai)
            them(loai, ten_van_ban(s[m.start():m.start() + 150]) if loai == "KHAC" else None)
            khoan, diem = [], []
        cuoi = m.end()
    bo_qua(cuoi)
    return ra


# "không thuộc trường hợp quy định tại Điều 256a": Điều được nhắc để loại trừ, không phải để áp dụng.
PHU_DINH = re.compile(r"(?:không\s+thuộc|không\s+áp\s+dụng|không\s+được\s+coi|chưa\s+đủ)(?=.{0,60}?" + _DAU + _DIEU + r"\s*(?:số\s*)?\d)", re.I)
CAT_CAU = re.compile(r"(?<=[.!?…])\s+(?=[\[\(“\"\-]*[A-ZÀ-ỸĐ\d])")


def rut_dieu_nhan_dinh(nhan_dinh, loai_an="hinh_su"):
    """rut_dieu trên phần nhận định, bỏ các câu có phủ định trong 60 ký tự trước "Điều"."""
    doan = [[]]  # các đoạn liền nhau giữa những câu bị bỏ, để Điều không ghép với tên luật ở bên kia câu đã bỏ
    for c in CAT_CAU.split(" ".join((nhan_dinh or "").split())):
        if PHU_DINH.search(c):
            doan.append([])
        else:
            doan[-1].append(c)
    return [x for d in doan for x in rut_dieu(" ".join(d), loai_an)]


# --- tội danh ----------------------------------------------------------------

def dieu_chinh(tieu_de):
    m = re.search(r"\(\s*điều\s+(\d+)", tieu_de, re.I)
    return int(m[1]) if m else None


def _gon(s):
    return " ".join(s.lower().replace("tuý", "túy").replace("toà", "tòa").split())


def dinh_toi(nhan_dinh, tieu_de):
    if not nhan_dinh:
        return None
    s = " ".join(nhan_dinh.split())
    cau = [c for c in re.split(r"(?<=[.!?…])\s+(?=[\[\(“\"\-]*[A-ZÀ-ỸĐ\d])", s) if c]
    # ghép các mảnh vụn kiểu "[2]." hay "TP." vào câu sau
    gop = []
    for c in cau:
        if gop and len(gop[-1]) < 15:
            gop[-1] += " " + c
        else:
            gop.append(c)
    m = re.search(r"([^-–(]+?)\s*\(\s*điều", tieu_de, re.I)
    toi = _gon(m[1]) if m else ""

    def diem_cau(c):
        c = _gon(c).replace("không phạm tội", "")
        cau_thanh = "cấu thành tội" in c or "cấu thành của tội" in c
        pham = re.search(r"phạm (?:vào )?tội", c)
        if not cau_thanh and not pham:
            return 0
        co_ten = bool(toi) and toi[:25] in c
        return 1 + 4 * co_ten + 3 * cau_thanh + ("đủ" in c) + ("điều" in c)

    if not gop:
        return None
    i = max(range(len(gop)), key=lambda k: (diem_cau(gop[k]), -k))
    if not diem_cau(gop[i]):
        return None
    return " ".join(gop[max(0, i - 2):i + 2])


# --- chạy --------------------------------------------------------------------

def doc_index():
    meta = {}
    for f in RAW.glob("index*.jsonl"):
        for dong in f.open(encoding="utf-8"):
            if dong.strip():
                try:
                    r = json.loads(dong)
                except json.JSONDecodeError:  # dòng đang được ghi dở
                    continue
                meta[r["id"]] = r
    return meta


# Tiêu đề "QUYẾT ĐỊNH" rồi tới "ĐÌNH CHỈ" / "CÔNG NHẬN" ở đầu văn bản (phân biệt hoa thường).
H_LA_QUYET_DINH = re.compile(r"(?m)^[ \t]*QUYẾT[ \t]+ĐỊNH[ \t]*:?\s+(?:(TẠM)[ \t]+)?(ĐÌNH[ \t]+CHỈ|CÔNG[ \t]+NHẬN)")


def loai_quyet_dinh(van_ban, m):
    """Lý do loại nếu văn bản là quyết định chứ không phải bản án, ngược lại None."""
    h = H_LA_QUYET_DINH.search(van_ban[:2000])
    if "so_ngay_toa" in m and not m["so_ngay_toa"]:
        return "so_ngay_toa rỗng"
    if h:
        return "tiêu đề " + " ".join(((h[1] or "") + " " + h[2]).split())
    return None


def xu_ly(f, m, van_ban):
    noi_dung, nhan_dinh, quyet_dinh = tach_phan(van_ban)
    loai = f.parent.name
    td = m.get("tieu_de", "")
    return {"id": f.stem, "loai": loai, "so_ngay_toa": m.get("so_ngay_toa"), "cap": m.get("cap"),
            "noi_dung": noi_dung, "nhan_dinh": nhan_dinh, "quyet_dinh": quyet_dinh,
            "dieu": rut_dieu(quyet_dinh, loai), "dieu_chinh": dieu_chinh(td),
            "dinh_toi": dinh_toi(nhan_dinh, td) if loai == "hinh_su" else None}


def thong_ke():
    ds = [json.loads(l) for l in RA.open(encoding="utf-8")]
    for loai in sorted({r["loai"] for r in ds}):
        n = [r for r in ds if r["loai"] == loai]
        du = sum(all(r[k] for k in ("noi_dung", "nhan_dinh", "quyet_dinh")) for r in n)
        # đếm Điều khác nhau, không đếm lặp theo khoản/điểm
        so_dieu = [len({(x["bo"], x["dieu"], x.get("hau_to"), x.get("van_ban")) for x in r["dieu"]}) for r in n]
        co_qd = [r for r in n if r["quyet_dinh"]]
        rong = [r for r in co_qd if not r["dieu"]]
        print(f"\n{loai}: {len(n)} bản án, tách đủ 3 phần {du} ({du / len(n):.1%}), "
              f"trung bình {sum(so_dieu) / len(n):.1f} Điều/bản án")
        print(f"  dieu rỗng: {so_dieu.count(0)}/{len(n)} ({so_dieu.count(0) / len(n):.1%}); "
              f"trong số có quyet_dinh: {len(rong)}/{len(co_qd)} ({len(rong) / max(1, len(co_qd)):.1%})")
        if loai == "hinh_su":
            print(f"  có dinh_toi: {sum(bool(r['dinh_toi']) for r in n)}, có dieu_chinh: {sum(r['dieu_chinh'] is not None for r in n)}")
        for r in rong:
            print(f"  rỗng {r['id']}: {' '.join(r['quyet_dinh'].split())[:300]}")
    for bo in ("BLHS", "BLDS"):
        dem = Counter()
        for r in ds:
            dem.update({f"{x['dieu']}{x.get('hau_to', '')}" for x in r["dieu"] if x["bo"] == bo})
        print(f"\n15 Điều {bo} hay gặp nhất (số bản án):")
        for d, c in dem.most_common(15):
            print(f"  Điều {d}: {c}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    RA.parent.mkdir(exist_ok=True)
    da_co = {json.loads(l)["id"] for l in RA.open(encoding="utf-8")} if RA.exists() else set()
    meta = doc_index()
    moi = loi = 0
    bi_loai = Counter()
    with RA.open("a", encoding="utf-8") as fo:
        for f in sorted(RAW.glob("*/*.pdf")):
            if f.stem in da_co:
                continue
            try:
                m = meta.get(f.stem, {})
                van_ban = doc_pdf(f)
                ly_do = loai_quyet_dinh(van_ban, m)
                if ly_do:
                    bi_loai[f.parent.name, ly_do] += 1
                    continue
                r = xu_ly(f, m, van_ban)
            except Exception as e:  # PDF hỏng hoặc đang tải dở: không ghi, lần sau thử lại
                print("lỗi", f.name, e)
                loi += 1
                continue
            fo.write(json.dumps(r, ensure_ascii=False) + "\n")
            moi += 1
    print(f"mới: {moi}, bỏ qua vì đã có: {len(da_co)}, lỗi: {loi}, loại vì là quyết định: {sum(bi_loai.values())}")
    for (loai, ly_do), c in sorted(bi_loai.items()):
        print(f"  {loai}, {ly_do}: {c}")
    thong_ke()


if __name__ == "__main__":
    main()
