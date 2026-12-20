import json, sys, re, collections
from retrieval import companion
d=json.load(open(sys.argv[1],encoding="utf-8"))
def chung(m):
    bo,so=m.split(" - "); n=int(re.match(r"\d+",so).group())
    return (bo=="BLHS" and n<=107) or (bo=="BLDS" and n<=157)
def nhom(h): return "1-10" if h<=10 else "11-20" if h<=20 else "21-50" if h<=50 else "ngoài 50"
vt=collections.Counter(); mat=collections.Counter(); duoc=collections.Counter(); tong=0
cau_mat=cau_duoc=0; so_chen=[]; vd=[]
for qid,q in d.items():
    uv=[tuple(x) for x in q["ung_vien"]]; goc=[m for m,_ in uv]
    moi=[x["ma"] for x in companion.ap_dung(uv[:50],giu=10,k=50)]
    so_chen.append(len(set(moi[10:20])-set(goc[10:20])))
    m_=d_=0
    for n in q["nhan"]:
        tong+=1; loai="chung" if chung(n) else "riêng"
        h=goc.index(n)+1 if n in goc else 999; h2=moi.index(n)+1 if n in moi else 999
        vt[(nhom(h),loai)]+=1
        if 11<=h<=20 and h2>20: mat[loai]+=1; m_+=1; vd.append((qid,n,h,h2))
        if h>20 and h2<=20: duoc[(loai, "ngoài 50" if h>50 else "21-50")]+=1; d_+=1
    cau_mat+=m_>0; cau_duoc+=d_>0
print("tổng nhãn",tong,"trong",len(d),"câu")
for k in ("1-10","11-20","21-50","ngoài 50"): print(k, "riêng",vt[(k,"riêng")],"chung",vt[(k,"chung")])
print("Điều đúng ở 11-20 bị đẩy ra khỏi 20:",dict(mat),"| số câu bị mất:",cau_mat, "| ví dụ:",vd[:6])
print("Điều đúng được kéo vào 20:",dict(duoc),"| số câu được:",cau_duoc)
print("trung bình số Điều mới chen vào hạng 11-20 mỗi câu:",round(sum(so_chen)/len(so_chen),2),"| câu không đổi gì:",sum(x==0 for x in so_chen))
