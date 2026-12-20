"""So phiếu cấu thành luật của hai model (sonnet, sol): đồng thuận theo trường, danh sách Điều lệch cần phân xử."""
import json, re, pathlib, collections
D = pathlib.Path(__file__).parent

def doc(ten):
    out = {}
    for f in sorted((D / "ket_qua" / ten).glob("lo_*.jsonl")):
        for l in f.read_text(encoding="utf-8").splitlines():
            if l.strip():
                try:
                    j = json.loads(l); out[j["dieu"]] = j
                except Exception:
                    pass
    return out

def am_tiet(x):
    if x is None: return set()
    if isinstance(x, list): x = " ".join(map(str, x))
    return set(re.findall(r"\w+", str(x).lower()))

def giong(a, b):
    A, B = am_tiet(a), am_tiet(b)
    if not A and not B: return 1.0
    return len(A & B) / max(1, len(A | B))

def so_dl(j):
    s = set()
    for k in j.get("cac_khung") or []:
        for d in k.get("dinh_luong") or []:
            s.add((d.get("dai_luong"), d.get("tu"), d.get("den")))
    return s

TRUONG = ["khach_the", "hanh_vi", "hau_qua", "loi", "chu_the", "van_de_xu_ly", "dieu_kien"]

if __name__ == "__main__":
    a, b = doc("sonnet"), doc("sol")
    chung = [k for k in a if k in b]
    lech, thong_ke = [], collections.defaultdict(list)
    for k in chung:
        x, y = a[k], b[k]
        ly_do = []
        if x.get("loai") != y.get("loai"): ly_do.append("loai")
        nk = (len(x.get("cac_khung") or []), len(y.get("cac_khung") or []))
        if nk[0] != nk[1]: ly_do.append(f"so_khung {nk}")
        dx, dy = so_dl(x), so_dl(y)
        if dx != dy: ly_do.append("dinh_luong")
        for t in TRUONG:
            g = giong(x.get(t), y.get(t)); thong_ke[t].append(g)
            if g < 0.2 and (am_tiet(x.get(t)) or am_tiet(y.get(t))): ly_do.append(t)
        thong_ke["loai"].append(float(x.get("loai") == y.get("loai")))
        thong_ke["so_khung"].append(float(nk[0] == nk[1]))
        thong_ke["dinh_luong"].append(float(dx == dy))
        if ly_do: lech.append({"dieu": k, "ly_do": ly_do})
    tom = {"sonnet": len(a), "sol": len(b), "chung": len(chung), "chi_sonnet": sorted(set(a) - set(b)),
           "dong_thuan_tb": {t: round(sum(v) / len(v), 3) for t, v in thong_ke.items()},
           "so_dieu_lech": len(lech)}
    (D / "data").mkdir(exist_ok=True)
    (D / "data" / "so_sanh.json").write_text(json.dumps({"tom_tat": tom, "lech": lech}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(tom, ensure_ascii=False, indent=1)[:1500])
