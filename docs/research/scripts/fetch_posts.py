import sys, time, json
from curl_cffi import requests
s = requests.Session(impersonate="chrome")
B="https://arctic-shift.photon-reddit.com/api/posts/search"
FIELDS=["id","subreddit","title","selftext","author","created_utc","score","num_comments","link_flair_text","permalink","url"]
def get(params):
    for i in range(6):
        try:
            r=s.get(B,params=params,timeout=90)
            if r.status_code==200: return r.json()["data"]
            print("retry",r.status_code,r.text[:120],file=sys.stderr)
        except Exception as e: print("err",e,file=sys.stderr)
        time.sleep(5*(i+1))
    return None
sub, after, out = sys.argv[1], sys.argv[2], sys.argv[3]
before=None; n=0
with open(out,"w") as f:
    while True:
        p={"subreddit":sub,"after":after,"limit":100,"sort":"desc"}
        if before: p["before"]=before
        d=get(p)
        if not d: break
        for x in d:
            f.write(json.dumps({k:x.get(k) for k in FIELDS})+"\n"); n+=1
        before=int(d[-1]["created_utc"])
        if len(d)<100: break
        time.sleep(1)
print(sub,n)
