"""Tải bản án hàng loạt từ congbobanan.toaan.gov.vn, bỏ file không có lớp chữ (ảnh scan).

Trang là ASP.NET WebForms: một POST với nút "Tìm kiếm" cho trang 1, các trang sau POST __EVENTTARGET=DropPages.
Mỗi mục có id -> PDF tại /3ta<id>t1cvn/ (không captcha). Kết quả vào raw/<loai>/<id>.pdf và raw/index_*.jsonl
(một dòng/bản án). File không có lớp chữ không lưu, vẫn ghi index. Các tiến trình chạy song song với khoảng trang
khác nhau, mỗi tiến trình một file index_<loai>_<tu>-<den>.jsonl; chạy lại bỏ qua id đã có trong mọi index.

    python -m experiments.judgment_corpus.download --loai 50 --tu 1 --den 5          # hình sự, trang 1..5 (20 mục/trang)
    python -m experiments.judgment_corpus.download --loai 0 --tu 1 --den 100 --luong 4
Mã loại: 50 hình sự, 0 dân sự, 1 hôn nhân gia đình, 2 kinh doanh thương mại, 3 lao động, 4 hành chính.
"""
import argparse, concurrent.futures, html, http.cookiejar, json, pathlib, re, time, urllib.parse, urllib.request
import pymupdf

D = pathlib.Path(__file__).parent
RAW = D / "raw"
HOST = "https://congbobanan.toaan.gov.vn"
URL = HOST + "/0tat1cvn/ban-an-quyet-dinh"
P = "ctl00$Content_home_Public$ctl00$"
LOAI = {"50": "hinh_su", "0": "dan_su", "1": "hngd", "2": "kdtm", "3": "lao_dong", "4": "hanh_chinh"}
NGUONG_CHU = 300  # ký tự trên 2 trang đầu; dưới mức này coi là ảnh scan


def _opener():
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    op.addheaders = [("User-Agent", "Mozilla/5.0")]
    return op


def _hid(t, name):
    m = re.search(r'id="%s" value="([^"]*)"' % name, t)
    return m.group(1) if m else ""


def _post(op, data):
    for lan in range(4):
        try:
            return op.open(urllib.request.Request(URL, urllib.parse.urlencode(data).encode()), timeout=120).read().decode("utf-8", "ignore")
        except Exception as e:
            print("  lỗi mạng, thử lại:", e); time.sleep(5 * (lan + 1))
    raise RuntimeError("không lấy được trang")


def trang(op, loai, so_trang, trang_truoc=None):
    """HTML trang kết quả thứ so_trang. Trang 1 là POST tìm kiếm; các trang sau cần viewstate của trang trước."""
    if trang_truoc is None:
        t0 = op.open(URL, timeout=120).read().decode("utf-8", "ignore")
        data = {"__EVENTTARGET": "", "__EVENTARGUMENT": "", "__LASTFOCUS": "", "__VIEWSTATE": _hid(t0, "__VIEWSTATE"),
                "__VIEWSTATEGENERATOR": _hid(t0, "__VIEWSTATEGENERATOR"), P + "txtKeyword": "", P + "Drop_Levels": "-1",
                P + "Drop_LEVEL_JUDGMENT_SEARCH": "-1", P + "Drop_STATUS_JUDGMENT_SEARCH": "0",
                P + "Drop_CASES_STYLES_SEARCH": loai, P + "Rad_DATE_FROM": "", P + "Rad_DATE_TO": "",
                P + "cmd_Left_search": "Tìm kiếm", P + "DropPages": "1"}
        t = _post(op, data)
        if so_trang == 1:
            return t
        trang_truoc = t
    data = {"__EVENTTARGET": P + "DropPages", "__EVENTARGUMENT": "", "__LASTFOCUS": "",
            "__VIEWSTATE": _hid(trang_truoc, "__VIEWSTATE"), "__VIEWSTATEGENERATOR": _hid(trang_truoc, "__VIEWSTATEGENERATOR"),
            P + "txtKeyword": "", P + "Drop_Levels": "-1", P + "Drop_LEVEL_JUDGMENT_SEARCH": "-1",
            P + "Drop_STATUS_JUDGMENT_SEARCH": "0", P + "Drop_CASES_STYLES_SEARCH": loai,
            P + "Rad_DATE_FROM": "", P + "Rad_DATE_TO": "", P + "DropPages": str(so_trang)}
    return _post(op, data)


def muc(t):
    """Các mục trong một trang kết quả."""
    seg = t[t.find('id="List_group_pub"'):]
    out = []
    for kh in re.findall(r'<div class="list-group-item">(.*?)<hr />', seg, re.S):
        m = re.search(r'/2ta(\d+)t1cvn/', kh)
        if not m:
            continue
        sp = lambda pat: html.unescape(re.sub(r"\s+", " ", (re.search(pat, kh, re.S) or [None, ""])[1])).strip()
        out.append({"id": m.group(1),
                    "so_ngay_toa": sp(r"<label>Bản án: </label><span>(.*?)<time>"),
                    "ngay_dang": sp(r"<time>\((.*?)\)</time>"),
                    "tieu_de": sp(r"line-height:18px\">(.*?)</span>"),
                    "cap": sp(r"<label>Cấp xét xử: </label><span>(.*?)</span>"),
                    "loai_an": sp(r"<label>Loại án:</label><span>(.*?)</span>")})
    so_trang = len(re.findall("<option", (re.search(r'name="%sDropPages".*?</select>' % re.escape(P), t, re.S) or [""])[0]))
    return out, so_trang


def tai_mot(m, thu_muc):
    """Tải PDF của một mục, kiểm lớp chữ. Trả về m kèm co_chu, so_ky_tu."""
    f = thu_muc / f"{m['id']}.pdf"
    for lan in range(3):
        try:
            data = urllib.request.urlopen(urllib.request.Request(f"{HOST}/3ta{m['id']}t1cvn/", headers={"User-Agent": "Mozilla/5.0"}), timeout=120).read()
            break
        except Exception as e:
            time.sleep(3 * (lan + 1)); data = None
    if not data or not data.startswith(b"%PDF"):
        return {**m, "co_chu": False, "so_ky_tu": -1, "loi": "không tải được"}
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
        n = sum(len(doc[i].get_text()) for i in range(min(2, len(doc))))
        so_trang_pdf = len(doc)
    except Exception:
        n, so_trang_pdf = -1, 0
    co_chu = n >= NGUONG_CHU
    if co_chu:
        f.write_bytes(data)
    return {**m, "co_chu": co_chu, "so_ky_tu": n, "so_trang_pdf": so_trang_pdf}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loai", default="50"); ap.add_argument("--tu", type=int, default=1); ap.add_argument("--den", type=int, default=1)
    ap.add_argument("--luong", type=int, default=3, help="số luồng tải PDF song song")
    ap.add_argument("--nghi", type=float, default=1.0, help="giây nghỉ giữa hai trang danh sách")
    a = ap.parse_args()
    thu_muc = RAW / LOAI.get(a.loai, a.loai); thu_muc.mkdir(parents=True, exist_ok=True)
    chi_so = RAW / f"index_{LOAI.get(a.loai, a.loai)}_{a.tu}-{a.den}.jsonl"  # mỗi tiến trình một file, chạy song song không giẫm nhau
    da_co = {json.loads(l)["id"] for f in RAW.glob("index*.jsonl") for l in f.open(encoding="utf-8") if l.strip()}
    op = _opener(); t = None; tong = dem_chu = 0
    with chi_so.open("a", encoding="utf-8") as fo, concurrent.futures.ThreadPoolExecutor(a.luong) as ex:
        for st in range(a.tu, a.den + 1):
            t = trang(op, a.loai, st, t if st > a.tu else None)
            ds, so_trang = muc(t)
            moi = [m for m in ds if m["id"] not in da_co]
            kq = list(ex.map(lambda m: tai_mot(m, thu_muc), moi))
            for r in kq:
                r["loai"] = LOAI.get(a.loai, a.loai); fo.write(json.dumps(r, ensure_ascii=False) + "\n"); da_co.add(r["id"])
            fo.flush()
            tong += len(kq); dem_chu += sum(r["co_chu"] for r in kq)
            print(f"trang {st}/{so_trang}: {len(ds)} mục, {len(moi)} mới, {sum(r['co_chu'] for r in kq)} có chữ | cộng dồn {dem_chu}/{tong}")
            time.sleep(a.nghi)


if __name__ == "__main__":
    main()
