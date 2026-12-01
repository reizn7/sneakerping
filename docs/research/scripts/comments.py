import sys, json, time, re, os
from curl_cffi import requests
s=requests.Session(impersonate="chrome")
out=sys.argv[1]; ids=sys.argv[2:]
db=json.load(open(out)) if os.path.exists(out) else {}
def flat(nodes,acc,depth=0):
    for n in nodes:
        d=n.get("data",n)
        if d.get("body"): acc.append({"id":d["id"],"author":d.get("author"),"score":d.get("score"),"depth":depth,"body":d["body"]})
        rep=d.get("replies")
        if isinstance(rep,dict): rep=rep.get("data",{}).get("children",[])
        if rep: flat(rep,acc,depth+1)
for i in ids:
    if i in db: continue
    for k in range(5):
        try:
            r=s.get("https://arctic-shift.photon-reddit.com/api/comments/tree",params={"link_id":"t3_"+i,"limit":9999},timeout=90)
            if r.status_code==200: break
        except Exception as e: pass
        time.sleep(6*(k+1))
    else:
        print(i,"FAILED",file=sys.stderr); continue
    acc=[]; flat(r.json().get("data",[]),acc); db[i]=acc
    json.dump(db,open(out,"w"),ensure_ascii=False)
    time.sleep(1.5)
for i in ids:
    print(f"\n##### {i} ({len(db.get(i,[]))} comments)")
    for c in db.get(i,[])[:int(os.environ.get("N","40"))]:
        print("  "*min(c["depth"],3)+f"[{c['score']}] "+re.sub(r"\s+"," ",c["body"])[:int(os.environ.get("W","300"))])
