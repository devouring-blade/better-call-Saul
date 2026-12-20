import json, sys, csv, random, collections
sys.argv=[sys.argv[0],sys.argv[1]]
exec(open(sys.argv[0].replace("thay.py","chan_doan.py"),encoding="utf-8").read().split("# 1. Điều ở hạng")[0])
chung={}
for r in csv.DictReader(open("benchmark/dieu_di_kem.csv",encoding="utf-8-sig")):
    if r["loai"]=="that": chung.setdefault(r["id"],[]).append(f"{r['bo_luat']} - {r['dieu_chung']}")
ids=sorted(d); random.Random(0).shuffle(ids); nua={"dò":ids[:len(ids)//2],"kiểm":ids[len(ids)//2:]}
def thay(uv,t,toi_da,chi_khong_keo=True):
    s,g,so=g_cua(uv); goc=[m for m,_ in uv][:20]
    vao=sorted((v for v in g if v not in goc and g[v]>=t and not (v not in s and v.startswith(companion.THU_TUC))),key=lambda v:-g[v])[:toi_da]
    ra=[m for m in reversed(goc[10:]) if not chi_khong_keo or g.get(m,0)==0][:len(vao)]
    return [m for m in goc if m not in ra]+vao[:len(ra)]
def r20(ds_id,ham,nhan_cua):
    a=b=0
    for i in ds_id:
        n=nhan_cua(i)
        if n: ds=ham([tuple(x) for x in d[i]["ung_vien"]][:50]); a+=sum(x in ds for x in n)/len(n); b+=1
    return a/b
cach={"không đồ thị":lambda uv:[m for m,_ in uv][:20], "chèn như cũ":lambda uv:[x["ma"] for x in companion.ap_dung(uv,giu=10,k=20)]}
for t in (0.3,0.6,0.8):
    for k in (1,2,3,5): cach[f"thay: ngưỡng {t}, tối đa {k}"]=lambda uv,t=t,k=k: thay(uv,t,k)
print(f"{'':28}"+"".join(f"{p+' '+l:>14}" for p in nua for l in ("tất cả","Đ.chung")))
for ten,ham in cach.items():
    print(f"{ten:28}"+"".join(f"{r20(nua[p],ham,f):>14.4f}" for p in nua for f in (lambda i:d[i]["nhan"], lambda i:chung.get(i))))
