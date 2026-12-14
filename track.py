import json, unicodedata, math
from collections import Counter
reasons=Counter()
from pathlib import Path
from datetime import datetime, timezone
now=datetime.now(timezone.utc)
def read(p,default):
    return json.loads(Path(p).read_text()) if Path(p).exists() else default
def norm(s): return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if c.isalnum())
def dt(s): return datetime.fromisoformat(s.replace('Z','+00:00'))
model=read('model.json',{}); players=model.get('players',{})
if not players: raise SystemExit('No model data; existing history unchanged')
history=read('predictions.json',{}); results=read('verified-results.json',{})
for m in read('odds.json',[]):
    reasons['examined']+=1
    try:
        key=str(m['id']); start=dt(m['commence_time']); a=m['home_team']; b=m['away_team']
        if key in history or m.get('live') or m.get('is_outright') or start<=now:
            reasons['already recorded or not upcoming singles']+=1; continue
        # Use the actual selected market timestamp for freshness.
        x,y=players.get(norm(a)),players.get(norm(b))
        if not x or not y or norm(a)==norm(b):
            reasons['missing or ambiguous player ratings']+=1; continue
        book=next(z for z in m['bookmakers'] if z['key']=='draftkings')
        market=next(z for z in book['markets'] if z['key']=='h2h' and not z.get('suspended_at') and not z.get('period') and z.get('line_type')=='main')
        if not 0 <= (now-dt(market['last_update'])).total_seconds() <= 900:
            reasons['stale market odds']+=1; continue
        prices={z['name']:z['price'] for z in market['outcomes']}
        if not all(isinstance(prices[n],(int,float)) and math.isfinite(prices[n]) and abs(prices[n])>=100 for n in (a,b)): continue
        reasons['eligible']+=1
        p=1/(1+10**((y['elo']-x['elo'])/400)); pick=a if p>=.5 else b
        history[key]={'id':key,'home':a,'away':b,'pick':pick,'probability':max(p,1-p),'odds':prices[pick],'marketFavorite':min((a,b),key=lambda n:prices[n]),'start':m['commence_time'],'recorded':now.isoformat(),'tour':m.get('tour',''),'tournament':m.get('tournament',''),'model':model.get('version','unknown'),'result':'Pending','confidence':'Low' if min(x['matches'],y['matches'])<15 else 'Moderate' if min(x['matches'],y['matches'])<50 else 'High'}
    except (KeyError,ValueError,TypeError,StopIteration) as e:
        reasons['invalid or missing field: '+type(e).__name__+': '+str(e)[:100]]+=1; continue
print('Tracking diagnostics:', json.dumps(dict(reasons),indent=2), flush=True)
for key,r in history.items():
    v=results.get(key,{})
    if r['result']!='Pending' or dt(r['start'])>now or not v.get('source'): continue
    if v.get('status')=='void': r.update(result='Void',source=v['source'])
    elif v.get('status')=='completed' and v.get('winner') in (r['home'],r['away']):
        r.update(result='Win' if v['winner']==r['pick'] else 'Loss',winner=v['winner'],score=v.get('score',''),source=v['source'])
Path('predictions.json').write_text(json.dumps(history,indent=2,ensure_ascii=False)+'\n')
print(f'{len(history)} locked predictions; {sum(r["result"] in ("Win","Loss") for r in history.values())} graded')
