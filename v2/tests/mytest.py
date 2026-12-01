from curl_cffi import requests

r = requests.get("https://www.reddit.com/r/SneakersIndia/", impersonate="chrome")
print(r.status_code)

with open("reddit.html", "w", encoding="utf-8") as f:
    f.write(r.text)