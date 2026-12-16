"""STEP08: freeze validated inputs and use the team's merge CLI once per run."""
import csv,json,sys,re,subprocess,shutil
from collections import Counter,defaultdict
from .run08 import D,PROFILE,load_heritage,cache_key,save
from . import ROOT
from .validate import Validator
from .dispute_rules import recover,group_links
from .cross_dispute import candidates
from .evidence import starter_ok
from .compare_runs import load
H={h['id']:h for h in load_heritage()}
Y=D/'yerim'
COL='heritage_id heritage_name person_name mention relation role evidence source'.split()
def write(p,rows,cols=None):
    rows=list(rows)
    fields=cols or list(dict.fromkeys(k for r in rows for k in r)) or COL
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fields,extrasaction='ignore')
        w.writeheader()
        for r in rows:
            w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()})
def read(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def era(r):
    if r['relation'] not in ('MENTIONS_PERSON','BUILT_BY'):return False
    m=r.get('mention') or r['person_name']
    return r['role']=='재위 시기' or bool(m and re.search(re.escape(m)+r'(?:\s*\([^)]*\)|[一-龥])*\s*(?:원년|\d+\s*년|때|재위)',r['evidence']) and not re.search(re.escape(m)+r'(?:\([^)]*\))?(?:이|가|은|는|의\s*명)',r['evidence']))
def stage(out,preview=False):
    assert PROFILE=='P31'
    out.mkdir(exist_ok=preview)
    v=Validator()
    buckets=defaultdict(list)
    processed=[]
    for i,h in H.items():
        p=D/'raw'/(i+'.json')
        if not p.exists():continue
        r=json.loads(p.read_text('utf8'))
        assert cache_key(h)==r['cache_key']
        ts=r['parsed']['triples']
        b=v.run(h,ts,source='llm',run_id='step08')
        b['accepted']+=recover(h,b['accepted'],v)
        for k,rows in b.items():buckets[k]+=rows
        processed.append(dict(id=i,name=h['ccbaMnm1'],cached=r['from_cache'],triples=len(ts),**{k:len(a) for k,a in b.items()}))
    for k,a in buckets.items():write(out/(k+'.csv'),a)
    write(out/'processed.csv',processed)
    acc=buckets['accepted']
    persons=[r for r in acc if r['object_kind']=='Person']
    write(out/'llm_original.csv',persons,COL)
    write(out/'chronology.csv',[dict(r,period=H[r['heritage_id']]['ccceName'],dates=re.findall(r'\d{3,4}년?|\d+세기',r['evidence'])) for r in persons if era(r)])
    write(out/'llm_인물유산.csv',[r for r in persons if not era(r)],COL)
    write(out/'cross.csv',candidates(acc,list(H.values()))+list(group_links(list(H.values()))))
    print(len(processed),Counter(r['relation'] for r in acc))
    if preview:return
    assert len(processed)==sum(bool((h['content'] or '').strip()) for h in H.values())
    for f in ['rule_v2_인물유산.csv','rule_v2_제외로그.csv']:shutil.copyfile(Y/f,out/f)
    for f in ['rule_v2_인물유산.csv','llm_인물유산.csv']:
        rows=read(out/f)
        assert list(rows[0])==COL and all(r['heritage_id'] in H for r in rows)
    assert all(starter_ok(r['evidence'],H[r['heritage_id']]['content']) for r in persons)
    assert not (out/'병합_넣을쌍.csv').exists()
    log=subprocess.check_output([sys.executable,str(Y/'merge_rule_llm.py'),str(ROOT/'_data/heritage_raw.json'),'rule_v2_인물유산.csv','llm_인물유산.csv'],cwd=out,encoding='utf8')
    print(log)
    (out/'merge.log').write_text(log,encoding='utf8')
if __name__=='__main__':
    stage(D/sys.argv[1], '--preview' in sys.argv)
