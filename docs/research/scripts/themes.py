import json,re,sys,collections,glob
THEMES={
 "size_hunt": r"\b(uk|us)\s?-?\s?(5|5\.5|6|10\.5|11|11\.5|12|13)\b|\bmy size\b|\bin my size\b|size (is )?(sold out|unavailable|not available|out of stock)|size available|\bsizes? left\b",
 "restock": r"restock|back in stock|re-?stock|out of stock|sold out|\boos\b",
 "price_drop_sale": r"price drop|dropped to|\bsale\b|\beors\b|end of reason|discount|\boff\b.*%|% ?off|markdown|cheapest|lowest price|best price|deal\b",
 "alert_tracker": r"\balert|notif(y|ication)|tracker|track(ing)? (the )?price|price history|wishlist|bot\b|telegram",
 "where_to_buy": r"where (can i|to|do i|should i) (buy|get|cop|find)|where.*(buy|get)|any (store|site|website)s?|which (site|store|website)",
 "legit_fake": r"\blegit\b|\bfake\b|\brep(s|lica)?\b|\bua\b|authentic|\bl ?c\b|legit check|first copy|1st copy|\bmaster copy",
 "delivery_trust": r"not (yet )?(delivered|received|shipped)|never (arrived|delivered|received)|delay|refund|cancel(l?ed)?|scam|scammed|chargeback|consumer (court|forum)|ghost(ed)?|no response|sourc(ed|ing)",
 "resale_price": r"resell|reseller|resale|stockx|goat\b|premium\b|markup|retail price|\bmrp\b|over ?priced",
 "compare_price": r"compare|comparison|cheaper (on|at|than)|price difference|same price",
 "nykaa_nike": r"nykaa|nike\.in|nike app|nike india|snkrs",
}
STORES=["myntra","ajio","nykaa","amazon","flipkart","tata cliq|tatacliq","superkicks","vegnonveg|vnv","crepdog|cdc\\b","culture circle|culturecircle","hypefly","mainstreet","dawntown","hustle culture","foot ?locker","nike","adidas","limited edt|limitededt","snkrs ?cart","kicksmachine","decathlon","stockx","goat\\b","myntra insider"]
rows=[]
for f in sys.argv[1:]:
    rows+= [json.loads(l) for l in open(f)]
tc=collections.Counter(); sc=collections.Counter()
for p in rows:
    t=(p["title"] or "")+" \n "+(p["selftext"] or "")
    tl=t.lower()
    p["_themes"]=[k for k,v in THEMES.items() if re.search(v,tl)]
    for k in p["_themes"]: tc[k]+=1
    for s in STORES:
        if re.search(r"\b("+s+r")",tl): sc[s.split("|")[0]]+=1
print("posts",len(rows))
for k,v in tc.most_common(): print(f"{k:18}{v:6} {100*v/len(rows):.1f}%")
print()
for k,v in sc.most_common(): print(f"{k:18}{v}")
