"""compare_outputs.py BASELINE CANDIDATE: exit 0 only if every recorded output is identical."""
import json,sys
a,b=(json.load(open(p)) for p in sys.argv[1:3])
n=bad=0
def walk(x,y,path):
    global n,bad
    if isinstance(x,dict) and isinstance(y,dict) and x.keys()==y.keys():
        for k in x: walk(x[k],y[k],f"{path}/{k}")
    elif isinstance(x,list) and isinstance(y,list) and len(x)==len(y) and x and not isinstance(x[0],(str,float,int)):
        for i,(p,q) in enumerate(zip(x,y)): walk(p,q,f"{path}/{i}")
    else:
        n+=1
        if x!=y: bad+=1; print("DIFF",path,"\n   was",repr(x)[:300],"\n   now",repr(y)[:300])
walk(a["results"],b["results"],"")
print(f"{n} values compared, {bad} differ"); print("env was",a["env"]); print("env now",b["env"])
sys.exit(1 if bad else 0)
