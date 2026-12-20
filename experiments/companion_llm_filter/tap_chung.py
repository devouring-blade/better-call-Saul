import sys
src=open(sys.argv[0].replace("tap_chung.py","thay.py"),encoding="utf-8").read().split("cach={")[0]
sys.argv[0]=sys.argv[0].replace("tap_chung.py","thay.py"); exec(src)
tap=[i for i in d if chung.get(i) and any(x in {m for m,_ in map(tuple,d[i]["ung_vien"])} or True for x in chung[i])]
def do(ham,k,nhan_cua):
    a=0
    for i in tap:
        n=nhan_cua(i); ds=ham([tuple(x) for x in d[i]["ung_vien"]][:50])[:k]; a+=sum(x in ds for x in n)/len(n)
    return a/len(tap)
def noi(uv): return [x["ma"] for x in companion.noi_di_kem(uv)]
def thay25(t,k): return lambda uv: thay(uv,t,k)+[m for m,_ in uv][20:25]
cach={"không đồ thị":lambda uv:[m for m,_ in uv], "chèn như cũ":lambda uv:[x["ma"] for x in companion.ap_dung(uv,giu=10,k=50)], "nối thêm 5":noi,
      "thay ngưỡng 0,3 tối đa 3":thay25(0.3,3),"thay ngưỡng 0,3 tối đa 5":thay25(0.3,5),"thay ngưỡng 0,6 tối đa 3":thay25(0.6,3)}
print(len(tap),"câu,",sum(len(chung[i]) for i in tap),"nhãn Điều chung")
print(f"{'':28}{'chung R@20':>12}{'chung R@25':>12}{'mọi nhãn R@20':>15}{'mọi nhãn R@25':>15}")
for ten,ham in cach.items():
    print(f"{ten:28}{do(ham,20,chung.get):>12.3f}{do(ham,25,chung.get):>12.3f}{do(ham,20,lambda i:d[i]['nhan']):>15.3f}{do(ham,25,lambda i:d[i]['nhan']):>15.3f}")
# nhãn Điều chung nằm ở đâu, đồ thị có với tới không
import collections
c=collections.Counter()
for i in tap:
    uv=[tuple(x) for x in d[i]["ung_vien"]]; goc=[m for m,_ in uv]; s,g,so=g_cua(uv[:50])
    for n in chung[i]:
        h=goc.index(n)+1 if n in goc else 999
        c[("1-20" if h<=20 else "21-50" if h<=50 else "ngoài 50", "có cạnh từ neo" if n in g else "không có cạnh")]+=1
for k,v in sorted(c.items()): print(k,v)
