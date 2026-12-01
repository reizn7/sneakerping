import json, time, sys
from curl_cffi import requests
s=requests.Session(impersonate="chrome")
Q=["sneakers","sneaker","superkicks","crepdog","culture circle","vegnonveg","hypefly","mainstreet","dawntown","new balance","asics","onitsuka","adidas samba","jordan","nike shoes","shoes myntra","shoes ajio","nykaa nike","running shoes sale","shoe size"]
topics={}
for q in Q:
    for page in (1,2):
        r=s.get("https://techenclave.com/search.json",params={"q":q,"page":page},timeout=40)
        if r.status_code!=200: print(q,r.status_code,file=sys.stderr); time.sleep(5); continue
        d=r.json()
        for t in d.get("topics",[]): topics[t["id"]]={"id":t["id"],"title":t["title"],"posts_count":t.get("posts_count"),"created_at":t.get("created_at"),"slug":t.get("slug")}
        if not d.get("grouped_search_result",{}).get("more_full_page_results"): break
        time.sleep(1.5)
    time.sleep(1.5)
json.dump(list(topics.values()),open(sys.argv[1],"w"),indent=1)
print(len(topics))
for t in sorted(topics.values(),key=lambda x:x["created_at"] or "",reverse=True): print(t["id"],t["created_at"][:10],t["posts_count"],t["title"][:90])
