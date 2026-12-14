"""Experimental historical Elo; no odds used in probability estimation."""
import csv, io, json, math, unicodedata, urllib.request
from datetime import datetime, timezone
from collections import defaultdict, deque
from pathlib import Path

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if c.isalnum())
def prob(a,b): return 1/(1+10**((b-a)/400))
now=datetime.now(timezone.utc)
ratings=defaultdict(lambda:1500.0); counts=defaultdict(int); recent=defaultdict(lambda:deque(maxlen=10)); names=defaultdict(set); matches=[]; sources=[]; missing=[]
for tour,repo,prefix in [('ATP','tennis_atp','atp_matches'),('WTA','tennis_wta','wta_matches'),('ATP','tennis_atp','atp_matches_qual_chall'),('ATP','tennis_atp','atp_matches_futures'),('WTA','tennis_wta','wta_matches_qual_itf')]:
    for year in range(2023, min(now.year, 2026)+1):
        url=f'https://raw.githubusercontent.com/Aneeshers/tennis-sackmann-archive/main/{tour.lower()}/{prefix}_{year}.csv'
        try:
            with urllib.request.urlopen(url,timeout=30) as r: data=r.read().decode('utf-8-sig')
        except Exception as e:
            print(f'Download failed: {url}: {e}', flush=True)
            missing.append(f'{prefix}_{year}: {type(e).__name__}'); continue
        sources.append(url)
        print(f"Loaded {prefix}_{year}: {len(data)} characters", flush=True)
        for row in csv.DictReader(io.StringIO(data)):
            try:
                date=datetime.strptime(row['tourney_date'],'%Y%m%d').replace(tzinfo=timezone.utc)
                # Tournament start date is not match date; conservative 14-day exclusion.
                if (now-date).days<14 or 'W/O' in row.get('score','') or 'RET' in row.get('score',''): continue
                w=(tour,row['winner_id']); l=(tour,row['loser_id'])
                if not all([w[1],l[1],row['winner_name'],row['loser_name']]): continue
                matches.append((date,row.get('tourney_id',''),int(row.get('match_num') or 0),w,l,row['winner_name'],row['loser_name']))
            except (ValueError,KeyError): continue
if not matches: raise SystemExit('No historical data available')
seen=set()
for date,t,num,w,l,wn,ln in sorted(matches):
    key=(date,t,num,w,l)
    if key in seen: continue
    seen.add(key)
    for k,n in [(w,wn),(l,ln)]: names[norm(n)].add(k)
    for k,n in [(w,wn),(l,ln)]:
        if len(n.split())==2: names[norm(" ".join(reversed(n.split())))].add(k)
    delta=24*(1-prob(ratings[w],ratings[l])); ratings[w]+=delta; ratings[l]-=delta
    counts[w]+=1; counts[l]+=1; recent[w].append(1); recent[l].append(0)
players={}
for n,ids in names.items():
    if len(ids)!=1: continue
    k=next(iter(ids))
    if counts[k]>=5: players[n]={'elo':round(1500+(ratings[k]-1500)*min(1,counts[k]/15),2),'matches':counts[k],'last10':sum(recent[k]),'recentN':len(recent[k])}
Path('model.json').write_text(json.dumps({'version':'elo-v3-shrunk-expanded-archive','attribution':'Jeff Sackmann; Aneeshers archival mirror; CC BY-NC-SA 4.0; noncommercial research only; https://github.com/Aneeshers/tennis-sackmann-archive','generated':now.isoformat(),'latestTournamentStart':max(m[0] for m in matches).isoformat(),'sources':sources,'missing':missing,'players':players},separators=(',',':')))
print(f'{len(players)} eligible player names; {len(seen)} historical matches; {len(missing)} unavailable files')
