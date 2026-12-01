import json, time, sys, re, html
from curl_cffi import requests
s=requests.Session(impersonate="chrome")
ids=[int(x) for x in sys.argv[2:]]
out=[]
for i in ids:
    r=s.get(f"https://techenclave.com/t/{i}.json?print=true",timeout=40)
    if r.status_code!=200: print(i,r.status_code); time.sleep(5); continue
    d=r.json()
    posts=[{"user":p["username"],"date":p["created_at"][:10],"text":html.unescape(re.sub(r"<[^>]+>"," ",p["cooked"])).strip()} for p in d["post_stream"]["posts"]]
    out.append({"id":i,"title":d["title"],"url":f"https://techenclave.com/t/{d['slug']}/{i}","posts":posts})
    time.sleep(1.5)
json.dump(out,open(sys.argv[1],"w"),indent=1,ensure_ascii=False)
for t in out:
    print("\n=====",t["title"],t["url"])
    for p in t["posts"][:25]: print("-",p["date"],re.sub(r"\s+"," ",p["text"])[:400])
