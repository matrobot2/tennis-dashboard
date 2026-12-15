import json, os, urllib.request, math
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
import unicodedata

def norm(s): return "".join(c for c in unicodedata.normalize("NFKD",s.casefold()) if c.isalnum())

def settle(history, events):
    counts=Counter(); by_id={}
    for e in events:
        if e.get('id') is not None: by_id.setdefault(str(e['id']), []).append(e)
    for key,r in history.items():
        if r.get('result')!='Pending': continue
        matches=by_id.get(str(key),[])
        if len(matches)!=1: counts['missing or duplicate ID']+=1; continue
        e=matches[0]
        if e.get('status')!='final': counts[str(e.get('status','unknown'))]+=1; continue
        try:
            a,b=norm(e['home_team']),norm(e['away_team'])
            names={norm(r['home']):r['home'],norm(r['away']):r['away']}
            if a==b or {a,b}!=set(names): counts['name mismatch']+=1; continue
            start=datetime.fromisoformat(r['start'].replace('Z','+00:00'))
            recorded=datetime.fromisoformat(r['recorded'].replace('Z','+00:00'))
            actual_start=datetime.fromisoformat(e['commence_time'].replace('Z','+00:00'))
            if recorded>=min(start,actual_start) or actual_start>datetime.now(timezone.utc): counts['invalid timing']+=1; continue
            x,y=e['home_score'],e['away_score']
            if not all(type(v) in (int,float) and math.isfinite(v) and v>=0 and int(v)==v for v in (x,y)) or (max(x,y),min(x,y)) not in {(2,0),(2,1),(3,0),(3,1),(3,2)}:
                counts['ambiguous set score']+=1
                print('Rejected score:', json.dumps({k:e.get(k) for k in ('id','tour','tournament','home_team','away_team','home_score','away_score','status','period','situation','last_play')},ensure_ascii=True), 'types:',type(x).__name__,type(y).__name__)
                continue
            winner=names[a if x>y else b]
            if r['pick'] not in names.values(): counts['invalid pick']+=1; continue
            r.update(result='Win' if winner==r['pick'] else 'Loss',winner=winner,score=f'{e["home_team"]} {x}–{y} {e["away_team"]}',source='PropLine final score',settled=datetime.now(timezone.utc).isoformat())
            counts['graded']+=1
        except (KeyError,TypeError,ValueError,AttributeError): counts['invalid fields']+=1
    return counts

def main():
    path=Path('predictions.json'); history=json.loads(path.read_text())
    req=urllib.request.Request('https://api.prop-line.com/v1/sports/tennis/scores?days_from=3',headers={'X-API-Key':os.environ['PROPLINE_API_KEY']})
    with urllib.request.urlopen(req,timeout=60) as response: events=json.load(response)
    if not isinstance(events,list) or not all(isinstance(e,dict) for e in events): raise ValueError('Unexpected scores response')
    counts=settle(history,events); print('Settlement diagnostics:',dict(counts))
    if counts['graded']:
        tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(history,indent=2,ensure_ascii=False)+'\n'); tmp.replace(path)
if __name__=='__main__': main()
