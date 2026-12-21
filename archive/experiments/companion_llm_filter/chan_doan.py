import json, sys, collections
from retrieval import companion
d=json.load(open(sys.argv[1],encoding="utf-8")); B=companion.bang()
def g_cua(uv, so_neo=10):
    diem=[x for _,x in uv]; thap,rong=min(diem),max(diem)-min(diem)
    s={m:(x-thap)/rong if rong else 1.0 for m,x in uv}; g=collections.Counter(); so=collections.Counter()
    for u in list(s)[:so_neo]:
        keo=collections.Counter()
        for ten,he in (("chung",1),("nhan_dinh",companion.LAMBDA)):
            for v,(n,p,lift) in B[ten].get(u,{}).items(): keo[v]+=s[u]*he*p*lift
        for v,x in keo.items(): g[v]+=x; so[v]+=1
    gm=max(g.values(),default=1)
    return s,{v:x/gm for v,x in g.items()},so
# 1. Điều ở hạng 11-20: đúng / sai, có được neo kéo không
A=collections.Counter(); ngoai=[]; trong=[]
for q in d.values():
    uv=[tuple(x) for x in q["ung_vien"]][:50]; s,g,so=g_cua(uv); nhan=set(q["nhan"]); goc=[m for m,_ in uv]
    for m in goc[10:20]:
        trong.append((m in nhan, g.get(m,0), so.get(m,0)))
    for v in g:
        if v not in goc[:20] and not (v not in s and v.startswith(companion.THU_TUC)):
            ngoai.append((v in nhan, g[v], so[v]))
def bang(ds,ten):
    print(ten, "tổng",len(ds),"đúng",sum(x[0] for x in ds))
    for lo,hi in ((0,0),(1e-9,0.1),(0.1,0.3),(0.3,0.6),(0.6,1.01)):
        c=[x for x in ds if (x[1]==0 if hi==0 else lo<=x[1]<hi)]
        if c: print(f"   điểm kéo {lo:.1f}-{hi:.1f}: {len(c):6} Điều, đúng {sum(x[0] for x in c):4} = {sum(x[0] for x in c)/len(c):.1%}")
    for k in (1,2,3,5):
        c=[x for x in ds if x[2]>=k]
        if c: print(f"   được >= {k} neo kéo: {len(c):6} Điều, đúng {sum(x[0] for x in c):4} = {sum(x[0] for x in c)/len(c):.1%}")
bang(trong,"Điều đang ở hạng 11-20:")
bang(ngoai,"Điều ngoài 20 mà đồ thị kéo tới:")
