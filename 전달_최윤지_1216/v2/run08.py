import hashlib,json,shutil,time,sys,os
from concurrent.futures import ThreadPoolExecutor
from . import PROFILE,V2_DIR
from .live_test import PROMPT_SHA,SCHEMA_SHA,CACHE_DIR,cache_key,call_one,build_chain,MODEL,load_heritage,EXTRACT_SYSTEM,Extracted
D=V2_DIR/'outputs/step08'
F=V2_DIR/'versions/STEP08_frozen'
def save(p,obj):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=1),encoding='utf8')
    tmp.replace(p)
def run():
    assert PROFILE=='P31' and PROMPT_SHA=='7bdbd04f7c72' and SCHEMA_SHA=='fa25ad8280b2'
    paths=list((V2_DIR/'v2').glob('*.py'))+[V2_DIR/'02_스키마/schema_v31.json']
    if not F.exists():
        F.mkdir()
        for p in paths: shutil.copyfile(p,F/p.name)
        (F/'prompt.txt').write_bytes(EXTRACT_SYSTEM.encode())
        save(F/'config.json',dict(model=MODEL,prompt=PROMPT_SHA,schema=SCHEMA_SHA,structured=Extracted.model_json_schema()))
        save(F/'sha256.json',{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in F.iterdir()})
    hashes=json.loads((F/'sha256.json').read_text())
    for p in paths:
        if p.name in hashes: assert hashlib.sha256(p.read_bytes()).hexdigest()==hashes[p.name]
    R=D/'raw'
    R.mkdir(parents=True,exist_ok=True)
    todo=[]
    for h in load_heritage():
        if not (h.get('content') or '').strip(): continue
        k=cache_key(h)
        dst=R/(h['id']+'.json')
        if dst.exists():
            assert json.loads(dst.read_text(encoding='utf8'))['cache_key']==k
            continue
        src=CACHE_DIR/PROMPT_SHA/(h['id']+'_'+k+'.json')
        if src.exists():
            r=json.loads(src.read_text(encoding='utf8'))
            if r.get('parsed') and r['heritage_id']==h['id']:
                save(dst,dict(r,cache_key=k,from_cache=True))
                continue
        todo.append(h)
    print('pending',len(todo),flush=True)
    if not todo or '--execute' not in sys.argv:return
    os.environ.update(LANGCHAIN_TRACING_V2="false",LANGSMITH_TRACING="false")
    chain,_=build_chain()
    def process(h):
        k=cache_key(h)
        r,p=call_one(chain,h,0)
        r.update(cache_key=k,from_cache=False,prompt_sha=PROMPT_SHA,schema_sha=SCHEMA_SHA)
        if r.get('error'):
            r['error']=r['error'].split(':')[0]
        save(D/(h['id']+'_'+str(time.time_ns())+'.attempt'),r)
        if p is not None:save(R/(h['id']+'.json'),r)
        return p is not None
    if not process(todo[0]):
        print('first request failed',flush=True)
        return
    with ThreadPoolExecutor(5) as pool:
        for i in range(1,len(todo),10):
            ok=sum(pool.map(process,todo[i:i+10]))
            print(i,ok,flush=True)
            if not ok:break
if __name__=='__main__':run()
