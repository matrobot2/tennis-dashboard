import json, os, urllib.request, urllib.error, math, unicodedata
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import quote
BASE='https://api.prop-line.com/v1/sports/tennis'
MAX_STATS=5

def norm(s): return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if c.isalnum())
def dt(s): return datetime.fromisoformat(s.replace('Z','+00:00'))
def now(): return datetime.now(timezone.utc)
def valid(v): return type(v) in (int,float) and math.isfinite(v) and v>=0 and int(v)==v

def fetch(suffix):
    req=urllib.request.Request(BASE+suffix,headers={'X-API-Key':os.environ['PROPLINE_API_KEY']})
    with urllib.request.urlopen(req,timeout=60) as response: return json.load(response)

def set_result(detail,key,names):
    if not isinstance(detail,dict) or str(detail.get('id'))!=str(key) or detail.get('status')!='final': return None
    a,b=norm(detail['home_team']),norm(detail['away_team'])
    if a==b or {a,b}!=set(names): return None
    totals={}
    for s in detail.get('stats',[]):
        if s.get('stat_type')!='sets_won': continue
        n=norm(s.get('player_name') or ''); v=s.get('stat_value')
        if n not in names: continue
        if not valid(v) or (n in totals and totals[n]!=v): return None
        totals[n]=int(v)
    if set(totals)!=set(names): return None
    x,y=totals[a],totals[b]
    if (max(x,y),min(x,y)) not in {(2,0),(2,1),(3,0),(3,1),(3,2)}: return None
    return names[a if x>y else b],f'{names[a]} {x}–{y} {names[b]} (sets)'

def settle(history,events,get_stats=fetch):
    counts=Counter(); by_id={}; candidates=[]
    for e in events:
        if e.get('id') is not None: by_id.setdefault(str(e['id']),[]).append(e)
    for key,r in history.items():
        if r.get('result')!='Pending': continue
        matches=by_id.get(str(key),[])
        if len(matches)!=1: counts['missing or duplicate ID']+=1; continue
        e=matches[0]
        if e.get('status')!='final': counts[str(e.get('status','unknown'))]+=1; continue
        try:
            a,b=norm(e['home_team']),norm(e['away_team']); names={norm(r['home']):r['home'],norm(r['away']):r['away']}
            if a==b or {a,b}!=set(names): counts['name mismatch']+=1; continue
            start,recorded,actual=dt(r['start']),dt(r['recorded']),dt(e['commence_time'])
            if recorded>=min(start,actual) or actual>now(): counts['invalid timing']+=1; continue
            if r['pick'] not in names.values(): counts['invalid pick']+=1; continue
            last=dt(r['stats_checked_at']) if r.get('stats_checked_at') else datetime.min.replace(tzinfo=timezone.utc)
            candidates.append((last,actual,key,r,names))
        except (KeyError,TypeError,ValueError,AttributeError): counts['invalid fields']+=1
    candidates.sort(key=lambda c:(c[0],c[1],str(c[2])))
    for i,(last,actual,key,r,names) in enumerate(candidates):
        if i>=MAX_STATS: counts['deferred by request cap']+=1; continue
        if (now()-last).total_seconds()<21600: counts['retry cooldown']+=1; continue
        counts['stats requests']+=1
        try:
            detail=get_stats('/events/'+quote(str(key),safe='')+'/stats')
            r['stats_checked_at']=now().isoformat()
            if dt(r['recorded'])>=dt(detail['commence_time']) or dt(detail['commence_time'])>now(): counts['invalid stats timing']+=1; continue
            result=set_result(detail,key,names)
            if result is None: counts['unverified set result']+=1; continue
            winner,score=result
            r.update(result='Win' if winner==r['pick'] else 'Loss',winner=winner,score=score,source='PropLine final sets_won',settled=now().isoformat())
            counts['graded']+=1
        except urllib.error.HTTPError as exc:
            counts['stats HTTP '+str(exc.code)]+=1
            if exc.code in (401,403,429,503): break
            r['stats_checked_at']=now().isoformat()
        except (OSError,KeyError,TypeError,ValueError,AttributeError):
            counts['stats error']+=1; r['stats_checked_at']=now().isoformat()
    return counts

def main():
    path=Path('predictions.json'); original=path.read_text(); history=json.loads(original)
    events=fetch('/scores?days_from=3')
    if not isinstance(events,list) or not all(isinstance(e,dict) for e in events): raise ValueError('Unexpected scores response')
    counts=settle(history,events); print('Settlement diagnostics:',dict(counts))
    if counts['stats requests']:
        tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(history,indent=2,ensure_ascii=False)+'\n'); tmp.replace(path)
if __name__=='__main__': main()
