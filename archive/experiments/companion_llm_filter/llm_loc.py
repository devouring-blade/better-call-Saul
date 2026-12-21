import sys, json, re
GOI = "--goi" in sys.argv
TAT_CA = "--tat-ca" in sys.argv         # cả 1.114 câu thay vì 148 câu có Điều chung
CA_HAI = "--ca-hai" in sys.argv         # 35 Điều đầu của bộ tìm + 15 Điều đồ thị đề cử
DOI_CHUNG = "--doi-chung" in sys.argv   # 15 Điều thêm lấy từ hạng 21-35 của bộ tìm thay vì từ đồ thị
src=open(sys.argv[0].replace("llm_loc.py","thay.py"),encoding="utf-8").read().split("cach={")[0]
sys.argv[0]=sys.argv[0].replace("llm_loc.py","thay.py"); exec(src)
from retrieval import llm
from retrieval.chunk import doc_dieu, ma
import csv as _csv
DIEU={ma(x):x for x in doc_dieu()}
HOI={r["id"]:r["cau_hoi"] for r in _csv.DictReader(open("benchmark/benchmark.csv",encoding="utf-8-sig"))}
HE_THONG="""Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật và một danh sách Điều luật ứng viên (mã, tên Điều, đoạn đầu).
Danh sách gồm các Điều bộ tìm thấy khớp câu hỏi và các Điều mà tòa án thường áp dụng kèm với chúng.
Hãy chọn những Điều mà câu trả lời cho câu hỏi này cần viện dẫn. Chọn cả Điều quy định trực tiếp vấn đề được hỏi lẫn Điều
phần chung thực sự cần cho tình huống (ví dụ tình tiết giảm nhẹ, tăng nặng, hình phạt, tuổi chịu trách nhiệm, thời hiệu,
điều kiện có hiệu lực của giao dịch) nếu tình tiết trong câu hỏi cho thấy cần. Không chọn Điều chỉ cùng chủ đề mà không cần dùng.
Xếp Điều quan trọng nhất trước. Chỉ dùng mã có trong danh sách.
Trả về đúng một JSON: {"chon": ["BLHS - 173", "..."]}"""
SO_NGOAI=15
SO_DAU = 35 if (CA_HAI or DOI_CHUNG) else 20
def ung_vien(i):
    uv=[tuple(x) for x in d[i]["ung_vien"]][:50]; s,g,so=g_cua(uv); goc=[m for m,_ in uv]
    if DOI_CHUNG: return goc, goc[:35]
    ngoai=sorted((v for v in g if v not in goc[:SO_DAU] and v in DIEU and not (v not in s and v.startswith(companion.THU_TUC))),key=lambda v:-g[v])[:SO_NGOAI]
    return goc, goc[:SO_DAU]+ngoai
def de(i):
    _,ds=ung_vien(i)
    dong=[f"{m} | {DIEU[m]['tieu_de']} | {' '.join((DIEU[m]['noi_dung'] or '').split()[:45])}" for m in ds]
    return f"Câu hỏi: {HOI[i]}\n\nỨng viên:\n"+"\n".join(dong)
tap=[i for i in d if TAT_CA or chung.get(i)]
TEN="thu_loc_1114_ca_hai" if CA_HAI and TAT_CA else "thu_loc_148_ca_hai" if CA_HAI else "thu_loc_1114_doi_chung" if DOI_CHUNG and TAT_CA else "thu_loc_148_doi_chung" if DOI_CHUNG else "thu_loc_148"
tl={}
for b in range(0,len(tap),120):   # ghi lại sau mỗi 120 câu, bị ngắt thì không mất
    tl.update(llm.chay(TEN,HE_THONG,{i:de(i) for i in tap[b:b+120]},goi=GOI))
print("có trả lời:",len(tl),"/",len(tap))
def loc(i):
    goc,ds=ung_vien(i); chon=[m for m in (tl.get(i,{}).get("chon") or []) if m in ds]; chon=list(dict.fromkeys(chon))
    return chon+[m for m in goc if m not in chon], chon
def do(ham,k,nhan_cua):
    co=[i for i in tap if nhan_cua(i)]
    return sum(sum(x in ham(i)[:k] for x in nhan_cua(i))/len(nhan_cua(i)) for i in co)/len(co)
def mrr(ham): 
    t=0
    for i in tap:
        ds=ham(i); h=[ds.index(n)+1 for n in d[i]["nhan"] if n in ds[:50]]; t+=1/min(h) if h else 0
    return t/len(tap)
goc_=lambda i:[m for m,_ in d[i]["ung_vien"]]
cach={"không đồ thị":goc_,"chèn như cũ":lambda i:[x["ma"] for x in companion.ap_dung([tuple(x) for x in d[i]["ung_vien"]][:50],giu=10,k=50)],
      "nối thêm 5":lambda i:[x["ma"] for x in companion.noi_di_kem([tuple(x) for x in d[i]["ung_vien"]][:50])],("LLM lọc, cả hai nguồn" if CA_HAI else "LLM lọc, không đồ thị" if DOI_CHUNG else "đồ thị đề cử + LLM lọc"):lambda i:loc(i)[0]}
moi=lambda i:d[i]["nhan"]
print(len(tap),"câu")
print(f"{'':26}{'MRR':>8}{'chung R@10':>12}{'chung R@20':>12}{'chung R@25':>12}{'mọi R@10':>10}{'mọi R@20':>10}{'mọi R@25':>10}")
for ten,ham in cach.items():
    print(f"{ten:26}{mrr(ham):>8.3f}{do(ham,10,chung.get):>12.3f}{do(ham,20,chung.get):>12.3f}{do(ham,25,chung.get):>12.3f}{do(ham,10,moi):>10.3f}{do(ham,20,moi):>10.3f}{do(ham,25,moi):>10.3f}")
sl=[len(loc(i)[1]) for i in tap]; dung=sum(len(set(loc(i)[1])&set(d[i]["nhan"])) for i in tap)
print("LLM chọn trung bình",round(sum(sl)/len(sl),1),"Điều/câu; trong đó đúng",dung,"/",sum(sl),f"= {dung/sum(sl):.1%}; phủ được",dung,"/",sum(len(d[i]['nhan']) for i in tap),"nhãn")
print("nhãn Điều chung nằm trong phần LLM chọn:",sum(len(set(loc(i)[1])&set(chung.get(i,[]))) for i in tap),"/ 188; nhãn chung có trong danh sách đưa LLM:",sum(len(set(ung_vien(i)[1])&set(chung.get(i,[]))) for i in tap))
a=b=c=e=0
for i in tap:
    goc,ds=ung_vien(i); chon=loc(i)[1]; ngoai=set(ds[20:]) if not CA_HAI else set(ds[35:])
    a+=len(set(chon)&ngoai); b+=len(set(chon)&ngoai&set(d[i]["nhan"])); c+=len(set(chon)&ngoai&set(chung.get(i,[]))); e+=len(ngoai&set(d[i]["nhan"]))
print("15 Điều thêm (ngoài 20 Điều đầu):",sum(len(ung_vien(i)[1])-(35 if CA_HAI else 20) for i in tap),"| có",e,"nhãn đúng | LLM chọn",a,"Điều trong đó, đúng",b,"(Điều chung:",c,")")
h=[sum(1 for n in chung.get(i,[]) if n in loc(i)[0][:5]) for i in tap]; h0=[sum(1 for n in chung.get(i,[]) if n in goc_(i)[:5]) for i in tap]
print("nhãn Điều chung trong 5 Điều đầu: trước",sum(h0),"sau",sum(h))
