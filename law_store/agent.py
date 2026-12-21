"""Module 2 - agent sửa đổi: Claude đọc một văn bản sửa đổi và gọi công cụ để tạo ĐỀ XUẤT sửa 4 bộ luật.

Agent không ghi vào kho và không tự gõ chữ luật:
  - chữ luật mới = các dòng [từ..đến] của chính văn bản sửa đổi, code tự chép (agent chỉ đưa số dòng);
  - cụm từ mới (thay_cum_tu) phải có thật trong văn bản sửa đổi;
  - khoản, điểm, cụm từ cũ phải có thật trong Điều đang có hiệu lực, không thì công cụ báo lỗi để agent sửa.
Kết quả: data/de_xuat/<số hiệu>.json, chờ người duyệt (web.py).
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import anthropic

from law_store import store
from law_store.document import RE_DIEU, _dong_ngoac, _mo_ngoac, doc_file, lay_thong_tin

MODEL = "claude-sonnet-5-5"          # đổi bằng AGENT_MODEL trong .env
GIA = (2.0, 10.0)                    # USD / 1 triệu token vào, ra (Sonnet 5.5); đọc cache 0,1x, ghi cache 1,25x
SO_VONG = 80
BO_LUAT = {"100/2015/QH13": "Bộ luật Hình sự 2015", "101/2015/QH13": "Bộ luật Tố tụng hình sự 2015",
           "91/2015/QH13": "Bộ luật Dân sự 2015", "92/2015/QH13": "Bộ luật Tố tụng dân sự 2015"}

HE_THONG = f"""Bạn cập nhật kho luật Việt Nam. Kho có 4 bộ luật:
{chr(10).join(f"- {so}: {ten}" for so, ten in BO_LUAT.items())}

Người dùng đưa một văn bản (luật, nghị quyết) đã đánh số dòng [n]. Hãy tìm MỌI chỉ dẫn trong đó làm thay đổi 4 bộ luật
trên và gọi công cụ cho từng chỉ dẫn. Bỏ qua chỉ dẫn sửa luật khác hoặc sửa các bộ luật cũ (1999, 2003, 2004, 2005).

Cách chọn công cụ:
- "Sửa đổi, bổ sung Điều X như sau" → thay (cả Điều). "Bổ sung Điều 217a vào sau Điều 217" → thay với dieu="217a".
- "Sửa đổi, bổ sung khoản 2 Điều X" → thay khoan="2". "Sửa đổi điểm a khoản 1" → thay khoan="1", diem="a".
  Một chỉ dẫn sửa nhiều khoản, nhiều điểm → gọi thay riêng cho từng khoản, từng điểm với đúng các dòng của nó.
- "Bổ sung khoản 2a vào sau khoản 2" → chen khoan="2". "Bổ sung điểm e vào khoản 1" → chen khoan="1".
  "Bổ sung điểm a1 vào sau điểm a khoản 1" → chen khoan="1", diem="a".
- "Bãi bỏ Điều / khoản / điểm" → bai_bo. "Bãi bỏ chương XII" → bai_bo với chuong="XII", không tự đoán dải Điều.
- "Thay cụm từ A bằng cụm từ B", "bỏ cụm từ A" (moi=""), "bổ sung cụm từ B vào sau cụm từ A" (cu="A", moi="A B"),
  sửa đoạn mở đầu của khoản → thay_cum_tu; sửa tên điều → thay_cum_tu với ten_dieu=true. Chép cụm từ đúng từng chữ.
  Một chỉ dẫn liệt kê nhiều vị trí (nhiều Điều, khoản, "đoạn 1", "đoạn 2") thì phải xử lý đủ từng vị trí.
- Văn bản đổi ngày bắt đầu có hiệu lực của chính bộ luật → doi_ngay.

Chữ luật mới: chỉ đưa số dòng dong_tu..dong_den, từ dòng mở ngoặc kép “ đến dòng đóng ngoặc kép ” của đoạn được chép.
Không đưa dòng chỉ dẫn vào khoảng đó. chi_dan là số dòng của câu chỉ dẫn (ví dụ dòng "3. Sửa đổi, bổ sung khoản 2 Điều 173 như sau:").
Số Điều, khoản, điểm đưa dạng "173", "2a", "đ" (không kèm chữ Điều, khoản, điểm).
Gọi nhiều công cụ trong một lượt khi được. Công cụ báo lỗi thì dùng doc_dieu xem Điều hiện tại rồi gọi lại cho đúng.
Xong hết thì trả lời ngắn: đã xử lý bao nhiêu chỉ dẫn, chỉ dẫn nào không xử lý được và vì sao."""

_VI_TRI = {"bo_luat": {"type": "string", "enum": list(BO_LUAT)},
           "khoan": {"type": "string", "description": "số khoản; bỏ trống nếu là cả Điều"},
           "diem": {"type": "string", "description": "tên điểm; bỏ trống nếu là cả khoản"},
           "chi_dan": {"type": "integer", "description": "số dòng của câu chỉ dẫn"}}
_MOT_DIEU = {"dieu": {"type": "string"}}
_NHIEU_DIEU = {"dieu": {"type": "array", "items": {"type": "string"}, "description": "một hoặc nhiều số Điều"}}
_DONG = {"dong_tu": {"type": "integer"}, "dong_den": {"type": "integer"}}


def _cong_cu(ten: str, mo_ta: str, thuoc_tinh: dict, bat_buoc: list[str]) -> dict:
    return {"name": ten, "description": mo_ta,
            "input_schema": {"type": "object", "properties": thuoc_tinh, "required": bat_buoc}}


CONG_CU = [
    _cong_cu("doc_dieu", "Xem Điều đang có hiệu lực (sau các lệnh đã gọi).",
             {"bo_luat": _VI_TRI["bo_luat"], **_MOT_DIEU}, ["bo_luat", "dieu"]),
    _cong_cu("thay", "Thay cả Điều / một khoản / một điểm bằng các dòng dong_tu..dong_den của văn bản. "
             "Điều chưa có thì thành Điều mới.", {**_VI_TRI, **_MOT_DIEU, **_DONG},
             ["bo_luat", "dieu", "dong_tu", "dong_den", "chi_dan"]),
    _cong_cu("chen", "Chèn các dòng dong_tu..dong_den vào cuối Điều, cuối khoản (nêu khoan) hoặc ngay sau một điểm "
             "(nêu khoan và diem).", {**_VI_TRI, **_MOT_DIEU, **_DONG},
             ["bo_luat", "dieu", "dong_tu", "dong_den", "chi_dan"]),
    _cong_cu("bai_bo", "Bãi bỏ cả Điều, một khoản hoặc một điểm. Bãi bỏ cả chương: đưa chuong, để dieu rỗng.",
             {**_VI_TRI, **_NHIEU_DIEU, "chuong": {"type": "string", "description": "số La Mã của chương, ví dụ XII"}},
             ["bo_luat", "dieu", "chi_dan"]),
    _cong_cu("thay_cum_tu", "Thay cụm từ cu bằng moi (moi rỗng = bỏ cụm từ) trong khoản / điểm; không nêu khoản thì "
             "thay trong cả Điều kể cả tên Điều. Chỉ sửa tên Điều: đặt ten_dieu=true.",
             {**_VI_TRI, **_NHIEU_DIEU, "cu": {"type": "string"}, "moi": {"type": "string"}, "ten_dieu": {"type": "boolean"}},
             ["bo_luat", "dieu", "cu", "moi", "chi_dan"]),
    _cong_cu("doi_ngay", "Đổi ngày bắt đầu có hiệu lực của cả bộ luật.",
             {"bo_luat": _VI_TRI["bo_luat"], "ngay": {"type": "string", "description": "YYYY-MM-DD"},
              "chi_dan": _VI_TRI["chi_dan"]}, ["bo_luat", "ngay", "chi_dan"]),
]

# Một Điều của văn bản sửa đổi là "liên quan" khi có dòng vừa nêu tên một trong 4 bộ luật vừa nói tới việc sửa.
_RE_TEN = re.compile(r"Bộ luật (?:Hình sự|Dân sự|Tố tụng hình sự|Tố tụng dân sự)|" + "|".join(BO_LUAT), re.I)
_RE_SUA = re.compile(r"sửa đổi|bổ sung|bãi bỏ|thay thế|thay (?:cụm )?từ|bỏ (?:cụm )?từ|hiệu lực", re.I)


def de_bai(dong: list[str]) -> str:
    """Văn bản đánh số dòng [n], chỉ giữ phần mở đầu và các Điều liên quan tới 4 bộ luật."""
    moc, trong_ngoac = [], False          # dòng mở đầu từng Điều của chính văn bản (không tính Điều nằm trong ngoặc kép)
    for i, s in enumerate(dong):
        if trong_ngoac:
            trong_ngoac = not _dong_ngoac(s)
        elif _mo_ngoac(s):
            trong_ngoac = True
        elif RE_DIEU.match(s):
            moc.append(i)
    doan = [(0, moc[0] if moc else len(dong))] + list(zip(moc, moc[1:] + [len(dong)]))
    out = []
    for n, (a, b) in enumerate(doan):
        if n == 0 or any(_RE_TEN.search(s) and _RE_SUA.search(s) for s in dong[a:b]):
            out += [f"[{i + 1}] {dong[i]}" for i in range(a, b)]
        else:
            out.append(f"(lược {b - a} dòng: {dong[a][:80]})")
    return "\n".join(out)


def nap_env() -> None:
    """Đưa ANTHROPIC_API_KEY và AGENT_MODEL trong .env vào biến môi trường."""
    tep = Path(__file__).resolve().parent.parent / ".env"
    if tep.is_file():
        for s in tep.read_text(encoding="utf-8-sig").splitlines():
            k, dau, v = s.partition("=")
            if dau and k.strip() in ("ANTHROPIC_API_KEY", "AGENT_MODEL"):
                os.environ.setdefault(k.strip(), v.strip().strip("'\""))


def _so(x) -> str | None:
    """'Điều 51.', 'khoản 2', 'a)' -> '51', '2', 'a'; rỗng -> None."""
    return re.sub(r"(?i)^(điều|khoản|điểm)\s*", "", str(x)).strip(" .)") or None


class PhienSua:
    """Một lần agent xử lý một văn bản: giữ các Điều đang sửa dở và danh sách lệnh đã nhận."""

    def __init__(self, path: str | Path):
        self.dong = doc_file(path)
        self.vb = {**lay_thong_tin(self.dong), "file": Path(path).name, "lenh": [], "duyet": {}}
        self.toan_van = " ".join(self.dong)
        truoc = [v for v in store.tat_ca(store.DE_XUAT)              # các văn bản sửa đổi có hiệu lực trước văn bản này
                 if v["so_hieu"] != self.vb["so_hieu"] and v["ngay_hieu_luc"] <= self.vb["ngay_hieu_luc"]]
        self.hien = {}      # (bộ luật, số Điều) -> Điều đang có hiệu lực ngay trước văn bản này, rồi sau từng lệnh
        for goc in store.tat_ca(store.GOC):
            dieu, _ = store.dung(goc, truoc, nhan=(store.DUYET, store.CHO))
            for so, cac_ban in dieu.items():
                self.hien[goc["so_hieu"], so] = store._mo(cac_ban[-1])

    def _trich(self, tu: int, den: int) -> list[str]:
        """Các dòng tu..den của văn bản, bỏ ngoặc kép bao ngoài."""
        if not 1 <= tu <= den <= len(self.dong):
            raise store.LoiLenh(f"số dòng {tu}..{den} không hợp lệ")
        ds = self.dong[tu - 1:den]
        if ds[0].startswith(("“", '"')):
            ds[0] = ds[0][1:]
        if ds[-1].count("”") > ds[-1].count("“"):               # ngoặc đóng của đoạn trích, không phải của chữ luật
            ds[-1] = re.sub(r"”[.;,]*$", "", ds[-1])
        return [s.strip() for s in ds if s.strip()]

    def goi(self, ten: str, vao: dict) -> str:
        """Thực hiện một lần gọi công cụ, trả câu báo lại cho agent. Lỗi thì ném LoiLenh."""
        bo = vao["bo_luat"]
        dieu = vao.get("dieu", "*")                                 # agent đưa một số Điều hoặc một danh sách
        cac_dieu = [_so(x) for x in (dieu if isinstance(dieu, list) else [dieu])]
        if vao.get("chuong"):               # bãi bỏ cả chương: lấy mọi Điều của chương đó trong bộ luật gốc
            dau_ten_chuong = f"Chương {vao['chuong']} "
            cac_dieu = [so for so, cac_ban in store.doc(store.GOC, bo)["dieu"].items()
                        if (cac_ban[0]["chuong"] or "").startswith(dau_ten_chuong)]
        if ten == "doc_dieu":
            d = self.hien.get((bo, cac_dieu[0]))
            if not d or d["bai_bo"]:
                return "Điều này chưa có hoặc đã bãi bỏ."
            return "\n".join([d["tieu_de"], *d["dong"]])
        lenh = {"lenh": ten, "bo_luat": bo, "chi_dan": self.dong[vao["chi_dan"] - 1][:300],
                "khoan": _so(vao.get("khoan") or ""), "diem": _so(vao.get("diem") or "")}
        if ten == "doi_ngay":
            self.vb["lenh"].append({**lenh, "dieu": "*", "ngay": vao["ngay"]})
            return "đã ghi"
        if ten in ("thay", "chen"):
            lenh["moi"] = self._trich(vao["dong_tu"], vao["dong_den"])
        elif ten == "thay_cum_tu":
            lenh.update(cu=vao["cu"], moi=vao["moi"], ten_dieu=bool(vao.get("ten_dieu")))
            them = vao["moi"].replace(vao["cu"], " ").strip()      # phần chữ mới thật sự
            van = self.toan_van.lower()                            # không xét hoa thường: cụm từ có thể đứng đầu câu
            if vao["moi"].lower() not in van and them.lower() not in van:
                raise store.LoiLenh(f"cụm từ mới «{vao['moi']}» không có trong văn bản sửa đổi")
        bao = []
        for dieu in cac_dieu:
            try:
                self.hien[bo, dieu] = store.ap_lenh(self.hien.get((bo, dieu)), {**lenh, "dieu": dieu})
                self.vb["lenh"].append({**lenh, "dieu": dieu})
                bao.append(f"Điều {dieu}: đã ghi")
            except store.LoiLenh as e:
                bao.append(f"Điều {dieu}: LỖI - {e}")
        if all("LỖI" in s for s in bao):
            raise store.LoiLenh("; ".join(bao))
        return "; ".join(bao)


def chay(path: str | Path, in_ra=print) -> dict:
    """Chạy agent trên một văn bản sửa đổi, lưu đề xuất, trả văn bản kèm lệnh và chi phí."""
    nap_env()
    phien = PhienSua(path)
    vb = phien.vb
    client, model = anthropic.Anthropic(), os.environ.get("AGENT_MODEL", MODEL)
    de = f"Văn bản {vb['so_hieu']} - {vb['ten']} (hiệu lực {vb['ngay_hieu_luc']}):\n\n" + de_bai(phien.dong)
    tin = [{"role": "user", "content": de}]
    token = {"vao": 0, "ghi_cache": 0, "doc_cache": 0, "ra": 0}
    ket = ""
    for _ in range(SO_VONG):
        with client.messages.stream(model=model, max_tokens=32000, system=HE_THONG, tools=CONG_CU, messages=tin,
                                    cache_control={"type": "ephemeral"}) as luong:
            r = luong.get_final_message()
        u = r.usage
        token["vao"] += u.input_tokens or 0
        token["ghi_cache"] += u.cache_creation_input_tokens or 0
        token["doc_cache"] += u.cache_read_input_tokens or 0
        token["ra"] += u.output_tokens or 0
        if r.stop_reason == "refusal":
            raise RuntimeError("model từ chối xử lý văn bản này")
        tin.append({"role": "assistant", "content": r.content})
        ket = "".join(b.text for b in r.content if b.type == "text") or ket
        goi = [b for b in r.content if b.type == "tool_use"]
        if not goi:
            break
        tra = []
        for b in goi:
            try:
                tra.append({"type": "tool_result", "tool_use_id": b.id, "content": phien.goi(b.name, b.input)})
            except (store.LoiLenh, KeyError, IndexError, TypeError) as e:
                tra.append({"type": "tool_result", "tool_use_id": b.id, "content": f"LỖI: {e}", "is_error": True})
        so_loi = sum(1 for t in tra if t.get("is_error"))
        in_ra(f"   {len(goi)} lần gọi công cụ, {so_loi} lỗi; tổng {len(vb['lenh'])} lệnh")
        tin.append({"role": "user", "content": tra})
    token_vao = token["vao"] + 1.25 * token["ghi_cache"] + 0.1 * token["doc_cache"]     # quy về giá token vào
    usd = token_vao * GIA[0] / 1e6 + token["ra"] * GIA[1] / 1e6
    vb["agent"] = {"model": model, "token": token, "usd": round(usd, 4), "ket_luan": ket}
    store.ghi(store.DE_XUAT, vb)
    return vb
