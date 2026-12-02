"""LLM đọc mọi văn bản đưa vào cổng (trừ văn bản hợp nhất): chỉ ra sửa Điều nào, lấy dòng chữ nào, từ ngày nào. Chữ luật do code cắt từ file, LLM không viết.

  1. Cắt văn bản theo Điều, chỉ giữ Điều nhắc tới 4 bộ luật và Điều hiệu lực (văn bản có tên sửa bộ luật: giữ hết).
  2. Mỗi Điều gửi LLM một lần, mỗi dòng có số (D12). LLM trả danh sách lệnh.
  3. Code kiểm: dòng và cụm từ có thật trong văn bản, ngày có viết trong văn bản. Điều bị sửa có thật trong kho hay không
     thì bước tạo đề xuất kiểm (lawdata/duyet/de_xuat.py). Không đạt thì lệnh thành "máy không hiểu" để người xem.

Câu trả lời được cất ở lawdata/nap/llm_da_doc/<số hiệu>.json: dựng lại kho dùng lại, không gọi LLM lần nữa.
Cấu hình trong .env: LLM_BASE_URL, LLM_API_KEY, LLM_MODEL. Không có khóa thì chỉ code khuôn câu đọc.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from lawdata.doc import vi_tri as VT
from lawdata.doc.hieu_luc import RE_TIEU_DE_HL, doc_ngay_ban_hanh
from lawdata.doc.tach_chi_dan import ChiDanTho, Nut, dung_dan_y, noi_dung_trich
from lawdata.kho import config

THU_MUC_DA_DOC = Path(__file__).resolve().parent / "llm_da_doc"
TOI_DA = 12000   # số ký tự một lần gửi
RE_BO_LUAT = re.compile(r"Bộ luật (?:Tố tụng hình sự|Tố tụng dân sự|Hình sự|Dân sự)", re.IGNORECASE)
RE_NGAY = re.compile(r"ngày (\d{1,2}) tháng (\d{1,2}) năm (\d{4})")
LOAI = ("sua_doi", "bo_sung", "bai_bo", "thay_cum_tu", "bo_cum_tu", "bo_sung_cum_tu", "doi_ten")

DE_BAI = """Bạn đọc một phần văn bản pháp luật Việt Nam và liệt kê mọi lệnh sửa đổi nhắm vào các bộ luật sau:
{bo_luat}
Văn bản được chia thành dòng, mỗi dòng có số D1, D2... Bỏ qua lệnh nhắm vào luật khác. KHÔNG viết lại nội dung luật, chỉ ghi số dòng.
Chữ trong ngoặc kép là nội dung mới của Điều luật, không phải lệnh.

Trả về đúng một đối tượng JSON: {{"lenh": [...]}}; không có lệnh nào thì {{"lenh": []}}. Mỗi lệnh gồm:
- loai: sua_doi | bo_sung | bai_bo | thay_cum_tu | bo_cum_tu | bo_sung_cum_tu | doi_ten
- bo_luat: số hiệu bộ luật bị sửa
- vi_tri: mảng vị trí bị sửa trong bộ luật đó, mỗi vị trí đầy đủ, ví dụ ["điểm a khoản 2 Điều 35"], ["khoản 1 Điều 5", "khoản 2 Điều 5"],
  ["tên Điều 10"]. Sửa hoặc thêm cả Điều thì ["Điều 10a"]. Lệnh nhiều Điều có chữ khác nhau thì tách thành nhiều lệnh.
- cau: số dòng của câu ra lệnh, ví dụ "D12"
- noi_dung: [dòng đầu, dòng cuối] của nội dung mới, ví dụ ["D13", "D20"]; không có thì null (sua_doi, bo_sung, doi_ten bắt buộc có)
- neo: với bo_sung khoản/điểm: vị trí đứng ngay trước phần thêm, ví dụ "khoản 2 Điều 35"; thêm vào cuối hoặc thêm cả Điều thì null
- cum_tu_cu, cum_tu_moi: chép đúng từng chữ như trong câu (bỏ ngoặc kép); không dùng thì null
- ngu_canh: {{"vi_tri": "trước" | "sau" | "đầu" | "cuối", "cum_tu": "..."}} nếu câu ghi trước/sau một cụm từ khác hoặc vào đầu/cuối; không thì null
- ngay: ngày lệnh này có hiệu lực, dạng YYYY-MM-DD
- dong_ngay: số dòng của câu quy định ngày đó

Một câu có nhiều lệnh thì ghi đủ từng lệnh. Không bỏ sót, không đoán."""


DE_BAI_BO_LUAT = """Bạn đọc phần hiệu lực của một bộ luật Việt Nam, mỗi dòng có số D1, D2...
Liệt kê mọi quy định của CHÍNH bộ luật này có ngày hiệu lực KHÁC ngày chung. Trả về đúng một JSON: {{"lenh": [...]}}, không có thì {{"lenh": []}}.
Mỗi mục: vi_tri (mảng, ví dụ ["Điều 43"], ["khoản 2 Điều 4"]; khoản và cả Điều thì tách thành mục riêng; văn bản không nêu số Điều thì []),
mo_ta (nội dung quy định đó), ngay (YYYY-MM-DD), dong_ngay (số dòng có ghi ngày đó, ví dụ "D12"). Không đoán số Điều.
Các bộ luật trong hệ thống:
{bo_luat}"""

DE_BAI_NGHI_QUYET = """Bạn đọc một phần nghị quyết của Hội đồng Thẩm phán, mỗi dòng có số D1, D2...
Với mỗi Điều của nghị quyết, cho biết nó hướng dẫn áp dụng Điều nào của các bộ luật sau (bộ luật khác thì bỏ):
{bo_luat}
Trả về đúng một JSON: {{"lenh": [...]}}. Mỗi Điều của nghị quyết một mục:
- dieu: số Điều của nghị quyết, ví dụ "2"
- huong_dan_cho: mảng {{"bo_luat": số hiệu, "vi_tri": ["khoản 1 Điều 65"]}}; không hướng dẫn Điều nào thì []
- chỉ ở Điều hiệu lực: ngay (YYYY-MM-DD, ngày nghị quyết có hiệu lực) và dong_ngay (số dòng ghi câu đó)
Chỉ nêu Điều luật có ghi số trong văn bản, không đoán."""

RE_DIEU_HL = re.compile(r"(?i)Điều \d+\s*\. *(?:hiệu lực|điều khoản) ")


class LoiLLM(Exception):
    pass


# ---------------- gọi LLM ----------------
def cau_hinh() -> dict | None:
    """LLM_BASE_URL, LLM_API_KEY, LLM_MODEL từ biến môi trường hoặc .env. Thiếu thì None."""
    bien = dict(os.environ)
    tep = Path(__file__).resolve().parents[2] / ".env"
    if tep.is_file():
        for s in tep.read_text(encoding="utf-8-sig").splitlines():
            k, dau, v = s.partition("=")
            if dau and not k.strip().startswith("#"):
                bien.setdefault(k.strip(), v.strip().strip("'\""))
    ch = {k: bien.get(k, "") for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL")}
    return ch if all(ch.values()) else None


def goi(he_thong: str, noi_dung: str) -> dict:
    ch = cau_hinh()
    if not ch:
        raise LoiLLM("chưa có LLM_BASE_URL, LLM_API_KEY, LLM_MODEL trong .env")
    yc = urllib.request.Request(
        ch["LLM_BASE_URL"].rstrip("/") + "/chat/completions",
        json.dumps({"model": ch["LLM_MODEL"], "messages": [{"role": "system", "content": he_thong},
                                                          {"role": "user", "content": noi_dung}]}).encode(),
        {"Content-Type": "application/json", "Authorization": f"Bearer {ch['LLM_API_KEY']}", "User-Agent": "python"})
    try:
        with urllib.request.urlopen(yc, timeout=300) as r:
            chu = json.loads(r.read())["choices"][0]["message"]["content"] or ""
    except urllib.error.HTTPError as e:
        raise LoiLLM(f"LLM trả lỗi {e.code}: {e.read()[:300].decode('utf-8', 'replace')}") from e
    except (OSError, ValueError, KeyError, IndexError) as e:
        raise LoiLLM(f"không gọi được LLM: {e}") from e
    m = re.search(r"\{.*\}", chu, re.DOTALL)
    try:
        kq = json.loads(m.group(0)) if m else None
    except ValueError:
        kq = None
    if not isinstance(kq, dict) or not isinstance(kq.get("lenh"), list):
        raise LoiLLM("LLM trả về không đúng mẫu JSON (có thể bị cắt giữa chừng)")
    return kq


# ---------------- cắt văn bản ----------------
def _danh_so(dong: list[str], dau: int, cuoi: int) -> str:
    return "\n".join(f"D{i + 1}: {dong[i]}" for i in range(dau, cuoi))


def cat_phan(dong: list[str]) -> list[str]:
    """Các phần gửi LLM: mỗi Điều cần đọc là một phần, Điều dài thì cắt theo khoản; phần nào cũng kèm Điều hiệu lực."""
    dan_y = dung_dan_y(dong)
    if not dan_y:
        raise LoiLLM("văn bản không có Điều nào")
    ten = " ".join(dong[:dan_y[0].dong])
    ca_van_ban = bool(re.search(r"(?i)sửa đổi", ten) and RE_BO_LUAT.search(ten))
    bien = [n.dong for n in dan_y] + [len(dong)]
    hl = "\n".join(_danh_so(dong, bien[i], bien[i + 1]) for i, n in enumerate(dan_y) if RE_TIEU_DE_HL.search(n.text))
    phan = []
    for i, n in enumerate(dan_y):
        dau, cuoi = bien[i], bien[i + 1]
        if RE_TIEU_DE_HL.search(n.text) or not (ca_van_ban or RE_BO_LUAT.search("\n".join(dong[dau:cuoi]))):
            continue
        moc = [dau, *[k.dong for k in n.con if k.dong > dau], cuoi]
        doan = [(dau, cuoi)]
        if sum(map(len, dong[dau:cuoi])) > TOI_DA:
            doan, bd = [], dau
            for a, b in zip(moc, moc[1:]):
                if a > bd and sum(map(len, dong[bd:b])) > TOI_DA:
                    doan.append((bd, a))
                    bd = a
            doan.append((bd, cuoi))
        for a, b in doan:
            dau_de = "" if a == dau else _danh_so(dong, dau, dau + 1) + "\n"
            phan.append(f"TÊN VĂN BẢN: {ten[:600]}\n\nPHẦN CẦN ĐỌC:\n{dau_de}{_danh_so(dong, a, b)}\n\nĐIỀU VỀ HIỆU LỰC:\n{hl}")
    return phan


def _he_thong(de_bai: str) -> str:
    return de_bai.format(bo_luat="\n".join(f"- {so}: {ten}" for so, (ten, _) in config.bo_luat().items()))


def _cat(so_hieu: str, lenh: list) -> Path:
    tep = tep_da_doc(so_hieu)
    tep.parent.mkdir(exist_ok=True)
    tep.write_text(json.dumps({"model": cau_hinh()["LLM_MODEL"], "lenh": [x for x in lenh if isinstance(x, dict)]},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    return tep


def doc_bang_llm(so_hieu: str, dong: list[str], nhom: str = "van_ban_sua_doi") -> Path:
    """Cho LLM đọc, cất câu trả lời. Đã đọc rồi thì không đọc lại."""
    if tep_da_doc(so_hieu).is_file():
        return tep_da_doc(so_hieu)
    if nhom == "bo_luat":
        bd = next((i for i, x in enumerate(dong) if RE_DIEU_HL.match(x)), max(0, len(dong) - 60))
        return _cat(so_hieu, goi(_he_thong(DE_BAI_BO_LUAT), _danh_so(dong, bd, len(dong)))["lenh"])
    if nhom == "nghi_quyet_hdtp":
        dau = [i for i, x in enumerate(dong) if re.match(r"Điều \d+\s*\.", x)] or [0]
        phan, bd = [], 0
        for i in dau[1:]:
            if sum(map(len, dong[bd:i])) > TOI_DA:
                phan.append((bd, i))
                bd = i
        phan.append((bd, len(dong)))
        ten = " ".join(dong[:dau[0]])[:1500]
        return _cat(so_hieu, [x for c, d in phan for x in goi(
            _he_thong(DE_BAI_NGHI_QUYET), f"PHẦN ĐẦU NGHỊ QUYẾT: {ten}\n\nPHẦN CẦN ĐỌC:\n{_danh_so(dong, c, d)}")["lenh"]])
    return _cat(so_hieu, [x for p in cat_phan(dong) for x in goi(_he_thong(DE_BAI), p)["lenh"]])


def _da_doc(so_hieu: str) -> list[dict]:
    tep = tep_da_doc(so_hieu)
    return json.loads(tep.read_text(encoding="utf-8"))["lenh"] if tep.is_file() else []


def hieu_luc_bo_luat(so_hieu: str, dong: list[str]) -> dict | None:
    """Bộ luật mới: {"rieng": {Điều: ngày}, "chua_ap": [câu]}. Chưa cho LLM đọc -> None."""
    if not tep_da_doc(so_hieu).is_file():
        return None
    rieng, chua = {}, []
    for x in _da_doc(so_hieu):
        try:
            ngay = _kiem_ngay(x, dong)
            vt = [y for v in x.get("vi_tri") or [] for y in VT.phan_tich(v)]
            if not vt or any(y.get("khoan") or not y.get("so_dieu") for y in vt):
                raise LoiLLM("không phải ngày riêng của cả Điều")
            rieng |= {y["so_dieu"]: ngay for y in vt}
        except (LoiLLM, VT.LoiViTri, TypeError) as e:
            chua.append(f"{', '.join(x.get('vi_tri') or []) or x.get('mo_ta')}, từ {x.get('ngay')} ({e})")
    return {"rieng": rieng, "chua_ap": chua}


def lien_ket_nghi_quyet(so_hieu: str, dong: list[str]) -> tuple[dict[str, list[dict]], date | None]:
    """Nghị quyết: ({Điều của nghị quyết: [Điều luật được hướng dẫn]}, ngày hiệu lực). Số Điều luật phải có trong văn bản."""
    chu, ra, ngay = "\n".join(dong), {}, None
    for x in _da_doc(so_hieu):
        if x.get("dong_ngay"):
            try:
                ngay = _kiem_ngay(x, dong)
            except LoiLLM:
                pass
        for h in x.get("huong_dan_cho") or []:
            try:
                ds = [y for v in h["vi_tri"] for y in VT.phan_tich(v)]
            except (VT.LoiViTri, KeyError, TypeError):
                continue
            for y in ds:
                if h.get("bo_luat") in config.bo_luat() and y.get("so_dieu") and re.search(rf"\b{y['so_dieu']}\b", chu):
                    t = {"so_hieu": h["bo_luat"], "so_dieu": y["so_dieu"], "khoan": y.get("khoan"), "diem": y.get("diem")}
                    if t not in ra.setdefault(str(x.get("dieu")), []):
                        ra[str(x.get("dieu"))].append(t)
    return ra, ngay


def tep_da_doc(so_hieu: str) -> Path:
    return THU_MUC_DA_DOC / (so_hieu.replace("/", "-") + ".json")


# ---------------- kiểm và đổi thành lệnh của kho ----------------
def _so_dong(x, n: int) -> int:
    m = re.fullmatch(r"D?(\d+)", str(x or "").strip())
    if not m or not 1 <= int(m.group(1)) <= n:
        raise LoiLLM(f"dòng {x} không có trong văn bản")
    return int(m.group(1)) - 1


def _gon(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _nut_chua(dan_y: list[Nut], i: int) -> Nut | None:
    """Điều / khoản / điểm của văn bản sửa đổi chứa dòng i."""
    nut, ds = None, dan_y
    while True:
        truoc = [n for n in ds if n.dong <= i]
        if not truoc:
            return nut
        nut = truoc[-1]
        ds = nut.con


def _kiem_ngay(x: dict, dong: list[str]) -> date:
    i = _so_dong(x.get("dong_ngay"), len(dong))
    try:
        ngay = date.fromisoformat(str(x.get("ngay")))
    except ValueError as e:
        raise LoiLLM(f"ngày {x.get('ngay')} không đọc được") from e
    co = {date(int(y), int(m), int(d)) for d, m, y in RE_NGAY.findall(dong[i])}
    if "ngày ký" in dong[i] or "thông qua" in dong[i] or "ban hành" in dong[i]:
        co.add(doc_ngay_ban_hanh(dong))
    if ngay not in co:
        raise LoiLLM(f"ngày {ngay} không có trong dòng D{i + 1}")
    return ngay


def _mot_lenh(x: dict, dong: list[str]) -> dict:
    loai = x.get("loai")
    if loai not in LOAI:
        raise LoiLLM(f"loại lệnh {loai} không có")
    cau = _gon(dong[_so_dong(x.get("cau"), len(dong))])
    nd = None
    if x.get("noi_dung"):
        a, b = (_so_dong(t, len(dong)) for t in (x["noi_dung"] if len(x["noi_dung"]) == 2 else x["noi_dung"] * 2)[:2])
        nd = noi_dung_trich(dong[a:b + 1])
    if loai in ("sua_doi", "bo_sung", "doi_ten") and not nd:
        raise LoiLLM("thiếu nội dung mới")
    ngu_canh = x.get("ngu_canh") or None
    for t in (x.get("cum_tu_cu"), x.get("cum_tu_moi"), (ngu_canh or {}).get("cum_tu")):
        if t and _gon(t) not in cau:
            raise LoiLLM(f"cụm từ “{t}” không có trong câu")
    if loai in ("thay_cum_tu", "bo_cum_tu") and not x.get("cum_tu_cu") or loai in ("thay_cum_tu", "bo_sung_cum_tu") and not x.get("cum_tu_moi"):
        raise LoiLLM("thiếu cụm từ")
    if loai == "bo_sung_cum_tu" and not ngu_canh:
        raise LoiLLM("không rõ bổ sung cụm từ vào chỗ nào")
    dich = [y for v in x.get("vi_tri") or [] for y in VT.phan_tich(v)]
    if not dich:
        raise LoiLLM("không rõ vị trí bị sửa")
    neo = None
    if loai == "bo_sung":
        neo = VT.phan_tich(x["neo"])[0] if x.get("neo") else {"cuoi_cua": {}}
    if loai == "doi_ten":
        dich = [{**y, "ten": True} for y in dich]
    return {"loai_lenh": loai, "dich": dich, "neo": neo, "cum_tu_cu": x.get("cum_tu_cu"),
            "cum_tu_moi": "" if loai == "bo_cum_tu" else x.get("cum_tu_moi"), "ngu_canh": ngu_canh, "noi_dung": nd}


def hang_tu_llm(so_hieu: str, dong: list[str]) -> list[dict]:
    """Câu trả lời của LLM -> các hàng chỉ dẫn cùng dạng với code khuôn câu (lawdata/nap/sua_doi.py)."""
    dan_y = dung_dan_y(dong)
    nhom: dict[tuple, dict] = {}
    for x in _da_doc(so_hieu):
        dich = x.get("bo_luat")
        if dich not in config.bo_luat():
            continue
        try:
            i = _so_dong(x.get("cau"), len(dong))
        except LoiLLM:
            i = 0
        nut = _nut_chua(dan_y, i)
        vi_tri = nut.vi_tri() if nut else "Điều 1"
        r = nhom.setdefault((dich, vi_tri), {
            "tho": ChiDanTho(thu_tu=0, so_hieu_dich=dich, vi_tri=vi_tri, cau_dan=dong[i], noi_dung_trich=None, la_cha=False,
                             vi_tri_cha=None, dong=i),
            "ngay_hieu_luc": None, "ngay_het_hieu_luc": None, "lenh": [], "trang_thai": "da_nhan_dien", "loi": [], "mau": "LLM"})
        try:
            ngay = _kiem_ngay(x, dong)
            if r["ngay_hieu_luc"] not in (None, ngay):
                raise LoiLLM("một câu mà có hai ngày hiệu lực khác nhau")
            r["ngay_hieu_luc"] = ngay
            l = _mot_lenh(x, dong)
            if l["noi_dung"]:
                r["tho"].noi_dung_trich = l["noi_dung"]
            trich = dong[i] + (f" “{l['noi_dung']}”" if l["noi_dung"] else "")
            r["lenh"].append({**l, "so_hieu": so_hieu, "vi_tri": vi_tri, "mau": "LLM", "trich_doan": trich,
                              "ngay_hieu_luc": ngay.isoformat(), "ngay_het_hieu_luc": None})
        except (LoiLLM, VT.LoiViTri, TypeError, AttributeError, KeyError) as e:
            r["loi"].append({"ma": "LLM", "chi_tiet": f"LLM đọc là {x.get('loai')} {x.get('vi_tri')}, nhưng {e}"})
    hang = sorted(nhom.values(), key=lambda r: r["tho"].dong)
    for t, r in enumerate(hang, 1):
        r["tho"].thu_tu = t
        if r["loi"]:       # một lệnh hỏng thì cả câu không áp, để người xem
            r.update(lenh=None, trang_thai="khong_nhan_dien")
    return hang
