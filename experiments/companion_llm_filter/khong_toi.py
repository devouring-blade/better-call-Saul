import sys, collections
src=open(sys.argv[0].replace("khong_toi.py","thay.py"),encoding="utf-8").read().split("cach={")[0]
sys.argv[0]=sys.argv[0].replace("khong_toi.py","thay.py"); exec(src)
vao=collections.defaultdict(dict)   # v -> {u: confidence}
for ten in ("chung","nhan_dinh"):
    for u,vs in B[ten].items():
        for v,(n,p,lift) in vs.items(): vao[v][u]=max(p,vao[v].get(u,0))
loai=collections.Counter(); theo_dieu=collections.defaultdict(collections.Counter); vd=[]
for i in d:
    if not chung.get(i): continue
    uv=[tuple(x) for x in d[i]["ung_vien"]]; goc=[m for m,_ in uv]; s,g,so=g_cua(uv[:50])
    for n in chung[i]:
        if n in goc[:20] or n in g: continue
        rieng=[x for x in d[i]["nhan"] if x not in chung[i]]
        if not vao[n]: k="A. bản án không viện dẫn Điều này (không có cạnh nào tới nó)"
        elif any(u in vao[n] for u in rieng):
            u=max((u for u in rieng if u in vao[n]),key=lambda u:vao[n][u]); h=goc.index(u)+1 if u in goc else 999
            k="B. có cạnh từ Điều chính của câu, nhưng Điều chính ở hạng 11-50" if h<=50 else "B'. có cạnh từ Điều chính, nhưng Điều chính ngoài 50"
            vd.append((i,n,u,h,vao[n][u]))
        elif any(u in vao[n] for u in goc[10:50]): k="C. có cạnh từ một Điều hạng 11-50 (không phải nhãn)"
        else: k="D. có cạnh, nhưng chỉ từ Điều không liên quan tới câu"
        loai[k]+=1; theo_dieu[k][n]+=1
for k,v in sorted(loai.items()): print(v,k,"|",theo_dieu[k].most_common(8))
print(vd[:8])
