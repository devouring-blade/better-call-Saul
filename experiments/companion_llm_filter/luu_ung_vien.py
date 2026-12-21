import json, sys
from retrieval import llm
from retrieval.search import TimKiem, W, rrf
from retrieval.evaluate import doc_cau_hoi
ts = TimKiem(); cau = doc_cau_hoi(set(ts.ten_dieu)); hoi = {q["id"]: q["cau_hoi"] for q in cau}
kn, doan = llm.khai_niem(hoi), llm.hyde(hoi); out = {}
for q in cau:
    xep = ts.tin_hieu(q["cau_hoi"], kn.get(q["id"]), doan.get(q["id"], ""))
    d = rrf(xep, W, len(ts.ten_dieu))
    out[q["id"]] = {"nhan": q["nhan"], "ung_vien": [(ts.ten_dieu[i], float(d[i])) for i in ts.gop(xep, W)[:100]]}
json.dump(out, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False)
print(len(out))
