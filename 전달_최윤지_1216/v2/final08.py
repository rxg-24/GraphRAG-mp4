"""STEP08 downstream QA. The only person merger is merge_rule_llm.py."""
from .questions08 import *
from . import V2_DIR
from .eval_step07f import load_ref
from .compare_runs import keyset,tgt
from .eval_dispute import _metrics
from .normalize import person_id
from .evidence import in_text
import hashlib

O=D/'merge'
def key(r):return r['heritage_id'],r['person_name']
def index(rows):return {key(r):r for r in rows}
def context(r):return H[r['heritage_id']]['content']
TEAM_NAMES=set()
def reason(r):
    n,m,e,t,rel=[r[k] for k in ['person_name','mention','evidence','heritage_name','relation']]
    if not starter_ok(e,context(r)):return '설명문 4-2 불일치'
    if not any(in_text(x,e) for x in m.split(' | ') if x):return '원문 내 인물 표기 없음'
    if len(n)<2 or re.fullmatch('.*씨|대조|대사간|문중|제자들|후손들|.+총독부',n) or (n.endswith('총') and t.startswith(n+' ')) or re.search(r'부윤$',m):return '성씨·직함·집단·지명 단독'
    if era(r) or (rel=="MENTIONS_PERSON" and re.search(re.escape(m)+r"대인\s*\d+",e)):return '시기 표기'
    close=any(len(n)==len(a)==3 and n!=a and n[::2]==a[::2] and (ord(n[1])-44032)//588==(ord(a[1])-44032)//588 and ord(n[1])%28==ord(a[1])%28 for a in TEAM_NAMES)
    if re.search(r'^(?:당|청|명|고려|조선)\s+\S+종$',m) or (n.endswith(('은','는')) and n[:-1]+'(' in context(r)) or close:
        return '국가·표기 차이 및 동명이인 확인 필요'
    if rel=='BUILT_BY':
        if re.search('명칭을 고쳐|이름을 고쳐',e):return '명칭 변경은 건물 중건이 아님'
        if re.search(r'탑$|좌상$|입상$',t) and re.search(r'세운 절|창건하여|사는|사\([^)]*\)는',e) and not re.search('세운 탑|탑을 세',e):return '사찰 내력과 부속 유산 구분'
        if re.search(r'묘 앞|비를 세웠|목탑을 짓게|재직할 때 지은|사랑채를 늘려|계책을 구하자',e):return '다른 대상·부속 건물·시점 또는 행위자 모호'
        if r['role']=='건립' and re.search('소장본|제작한',e):return '문서 제작과 건립 구별'
    if rel=='RELIC_OF' and not re.search(r'유품|소지|쓰던|사용하|사용한|소장하',e):return '서간·소유 이력만으로 유품 확정 불가'
    if rel=='WRITTEN_BY' and re.search('지은 곳|우물 옆|이 곳에 .*비문',e):return '장소와 저술 대상 구분'
    return ''
def main(out):
    assert PROFILE=='P31'
    out.mkdir()
    raw=read(O/'accepted.csv')
    rules=read(O/'rule_v2_인물유산.csv')
    llm=read(O/'llm_인물유산.csv')
    merged=read(O/'병합_인물유산.csv')
    flagged=read(O/'병합_검토.csv')
    decisions=index(read(D/'reviewed_decisions.csv'))
    sys.path.insert(0,str(Y))
    import merge_rule_llm as team
    assert team.COLUMNS==COL
    TEAM_NAMES.update(team.PERSONS)
    clean=team.clean_llm(llm,{i:h['content'] for i,h in H.items()},team.build_alias_map(),[])
    rule=index(rules)
    comparison=[]
    for k in sorted(set(rule)|set(clean)):
        a,b=rule.get(k,{}),clean.get(k,{})
        status=('LLM만' if not a else '규칙만' if not b else '관계 충돌' if a['relation']!=b['relation'] else '역할 차이' if a['role']!=b['role'] else '일치')
        comparison.append(dict(heritage_id=k[0],heritage_name=H[k[0]]['ccbaMnm1'],person_name=k[1],scope='21명' if k[1] in team.PERSONS else '외부',status=status,rule=a,llm=b))
    write(out/'comparison.csv',comparison)
    audit=[]; pending=[]; changes=[]; persons=[]; pe=[]; he=[]; disputes=[]
    checks=index(flagged)
    assert len(checks)==len(flagged)
    names=Counter(r['heritage_id'] for r in merged if r['relation']=='BUILT_BY' and r['role'] in ('건립','창건') and '고택' in r['heritage_name'])
    for orig in merged:
        r=orig.copy()
        k=key(r)
        if k in checks:
            f=checks[k]
            dec=decisions.get(k,{})
            if dec.get('digest')!=hashlib.sha256(json.dumps(f,sort_keys=True).encode()).hexdigest():raise ValueError('검토표 변경')
            decision=dec['decision']
            if decision.startswith('llm:'):
                r=next(l.copy() for l in llm if key(l)==k and l['relation']==decision.split(':')[1])
            audit.append(dict(**f,rule=rule.get(k,{}),llm=[l for l in llm if key(l)==k],content=context(r),decision=decision,rationale=dec['reason'],auto_load=False))
            if decision=='distinct':
                variants=[l for l in llm if key(l)==k]
                assert {l['relation'] for l in variants}=={'BUILT_BY','LIVED_IN'}
                for l in variants:
                    assert not reason(l) and re.search('은거|살던' if l['relation']=='LIVED_IN' else '지었|세운',l['evidence'])
                    persons.append(l.copy())
                    changes.append(dict(l,reason=dec['reason']))
                continue
            if decision=='hold':
                pending.append(dict(r,reason=dec['reason']))
                continue
            changes.append(dict(r,previous=orig,reason=dec['reason'],method='원문 대조',lineage=orig['source']))
        why=reason(r)
        if names[k[0]]>1 and r['relation']=='BUILT_BY' and r['role'] in ('건립','창건'):why='동일 가옥 건립자 상충'
        if why:
            pending.append(dict(r,reason=why))
            continue
        if r['relation']=='BUILT_BY' and re.search(re.escape(r['person_name'])+r'(?:이|가)\s*\d+년에\s*완성',r['evidence']):
            changes.append(dict(r,reason='주어가 명시된 완성 구문'))
            r['role']='완공'
        if r['relation']=='MENTIONS_PERSON' and r['person_name'].endswith('왕') is False:
            name=r['person_name']
            if (k[0],name+'왕') in index(merged) and name+'왕' in context(r):
                pending.append(dict(r,reason='왕호 생략 별칭 중복 확인'))
                continue
        if r['relation']=='MENTIONS_PERSON' and re.search(r'([가-힣]+)\(([가-힣]+왕)\)',r['mention']):
            pending.append(dict(r,reason='괄호 왕명 중복'))
            continue
        persons.append(r)
    # Only previously reviewed triples with direct event and action in one continuous span.
    for r in read(O/'review.csv'):
        e=r['evidence']
        if not starter_ok(e,context(r)):continue
        if r['relation'] in ('DAMAGED_IN','REBUILT_AFTER') and r['event'] and re.search(re.escape(r['event'])+r'(?:으로| 때)\s*불(?:탄 뒤|타고)[^.]{0,65}(?:다시 지었|새로 사당을 지어)',e):
            he.append(dict(r,source='rule',check='explicit_damage_then_rebuild',certainty='확정'))
            changes.append(dict(r,reason='동일 문장에 사건·소실·재건 동시 명시'))
        if r['relation']=='BUILT_BY' and r['person_name'] and re.search(re.escape(r['person_name'])+r'(?:이|가)\s*\d+년에\s*완성',e) and key(r) not in index(merged):
            persons.append(dict(r,source='rule',role='완공'))
            changes.append(dict(r,reason='완성 주체 명시'))
    # Local alias only when full name occurs in the same text and the short form is unambiguous.
    for r in persons:
        n=r['person_name']
        if r['relation']=='MENTIONS_PERSON' and len(n)==3 and r['heritage_name'].endswith('사지') and n in context(r):
            match=re.search(r'[^.\n]*?(?<![가-힣])'+re.escape(n[1:])+r'(?:은|는)[^.]{1,38}'+re.escape(r['heritage_name'].split()[-1][:-1])+r'를 지어[^.]*[.]',context(r))
            if match and len({p['person_name'] for p in persons if p['heritage_id']==r['heritage_id'] and p['person_name'].endswith(n[1:])})==1:
                changes.append(dict(r,reason='동일 설명문에 본명과 약칭 및 해당 절을 지은 구문'))
                r.update(relation='BUILT_BY',role='창건',mention=n[1:],evidence=match[0].strip(),source='rule')
    for r in raw:
        if r['relation']=='PARTICIPATED_IN':
            if re.search(r'조카\s*'+re.escape(r['person_name']),r['evidence']) and len(r['person_name'])==2:
                pending.append(dict(r,reason='친족의 성 생략, 본명 확인 필요'))
            else:pe.append(dict(r,via_heritage_id=r['heritage_id']))
        elif r['object_kind']=='Event':he.append(r)
        elif r['relation']=='HAS_DISPUTE':
            disputes.append(dict(r,source='rule' if r['source']=='rule_date' else r['source'],source_heritage_id=r['heritage_id'],method=r['source']))
    for x in read(O/'cross.csv'):
        i=x['target_heritage_id']
        if x['status'].startswith('후보') and not any(r['heritage_id']==i for r in disputes):
            disputes.append(dict(heritage_id=i,heritage_name=x['target_name'],source_heritage_id=x['source_heritage_id'],relation='HAS_DISPUTE',role=x['source_kind'],alternative=x['alternative'],evidence=x['evidence'],source='rule',method=x['matched_in'],certainty='추정'))
    for r in disputes:
        r.update(topic='무덤 주인',kind=r['role'],key=r['heritage_id']+'-L1',attribution=r['certainty'],reason=r['evidence'],source_name=H[r['source_heritage_id']]['ccbaMnm1'])
    for r in he:
        r.update(rebuilt=r['year'] if r['relation']=='REBUILT_AFTER' else '')
    for r in pe+he:
        r.update(id=r['heritage_id'],name=r['heritage_name'],rel=r['relation'])
    for r in persons:
        # The loader splits ellipses before stripping parenthetical quotations.
        short=re.split(r'\(\s*(?:\.\.\.|…)',r['evidence'])[0].rstrip()
        if short!=r['evidence'] and r['relation']=='MENTIONS_PERSON' and in_text(r['person_name'],short):
            changes.append(dict(r,reason='괄호 안 말줄임표 앞의 연속 원문만 내보냄'))
            r['evidence']=short
    for r in persons+pe:
        r['person_id']=person_id(r['person_name'])
    for r in persons:
        if r['source']=='llm' and r['relation']=='HONORS' and r['role']=='제향' and '추모' in r['evidence'] and not re.search('제향|향사|위패|배향|모시|봉향',r['evidence']):r['role']='추모'
    timeline=read(O/'chronology.csv')
    timeline.extend(dict(r,period=H[r['heritage_id']]['ccceName'],dates=re.findall(r'\d{3,4}년?|\d+세기',r['evidence'])) for r in pending if r['reason']=='시기 표기')
    write(out/'chronology.csv',timeline)
    write(out/'heritage_dates.csv',[dict(heritage_id=i,heritage_name=h['ccbaMnm1'],period=h['ccceName'],construction_evidence=[s.strip() for s in re.split(r'(?<=[.!?])\s+|\n',h['content'] or '') if re.search(r'년|세기|당시',s) and re.search(r'창건|완성|건립|세웠|세운|지었|지어|중건|중창|건축|조성',s)]) for i,h in H.items()])
    allrows=persons+he+pe+disputes
    for r in allrows:
        body=H[r.get('source_heritage_id',r['heritage_id'])]['content']
        assert starter_ok(r['evidence'],body),r
        if r['evidence'] not in body:
            offsets=[j for j,c in enumerate(body) if not c.isspace()]
            text=''.join(body[j] for j in offsets)
            needle=''.join(r['evidence'].split())
            start=text.index(needle)
            changes.append(dict(r,reason='원문 공백과 개행 복원'))
            r['evidence']=body[offsets[start]:offsets[start+len(needle)-1]+1]
    assert len(keyset(allrows))==len(allrows)
    write(out/'heritage_person_relations.csv',persons,COL)
    write(out/'heritage_event_relations.csv',he,'heritage_id heritage_name event relation role certainty result year rebuilt evidence source id name rel'.split())
    write(out/'person_event_relations.csv',pe,'person_id person_name mention event relation role result certainty year via_heritage_id heritage_id heritage_name evidence evidence_more source'.split())
    write(out/'heritage_dispute_relations.csv',disputes,'heritage_id heritage_name relation key topic kind alternative attribution reason evidence source source_heritage_id source_name method'.split())
    write(out/'pending.csv',[dict(r,content=context(r)) for r in pending])
    write(out/'decisions.csv',changes)
    for z in audit:
        z['selected']=[(r['relation'],r['role'],r['source']) for r in persons if key(r)==key(z)]
    write(out/'merge_review_full.csv',audit)
    write(out/'source_index.csv',[dict(r,scope='부속 자료' if r['relation']=='WRITTEN_BY' and re.search('편액|현판|기문',r['evidence']) else '본문',merge_review=key(r) in checks) for r in persons])
    report(out,persons,he,pe,disputes,comparison,pending)
def report(out,persons,he,pe,disputes,comparison,pending):
    allrows=persons+he+pe+disputes
    _,ref=load_ref()
    scope={k[0] for k in ref}
    keys=keyset([r for r in allrows if r['heritage_name'] in scope])
    hits={k for k,v in ref.items() if v=='must'}
    gold={g['id']:g for g in read(V2_DIR/'01_이설/gold_dispute_31.csv')}
    dp={r['heritage_id']:r for r in disputes}
    stats=_metrics(gold,set(dp))
    audit=[]
    for i,g in gold.items():
        r=dp.get(i,{})
        audit.append(dict(**g,pred=r.get('kind',''),span=r.get('evidence',''),kind_ok=r.get('kind','')==g['kind'],source_ok=not r or r['source_heritage_id']==g['source_heritage_id']))
    write(out/'audit31.csv',audit)
    write(out/'audit23.csv',[dict(name=k[0],relation=k[1],target=k[2],label=v,present=k in keys) for k,v in ref.items()])
    questions=structured()
    questions['C04']=[(r['heritage_name'],H[r['heritage_id']]['ccmaName'],r['role']) for r in persons if r['person_name']=='김유신']
    questions['Q01']={n:[r['heritage_name'] for r in persons if r['person_name']==n and '병자호란' not in context(r)] for n in sorted({x['person_name'] for x in pe if x['event']=='병자호란'})}
    ev=lambda rel:{r['heritage_name'] for r in he if r['relation']==rel and r['event']=='임진왜란'}
    questions['Q02']=sorted(ev('DAMAGED_IN')&ev('REBUILT_AFTER'))
    questions['Q03']=Counter('통일신라' if H[i]['ccceName'].startswith('통일신라') else '신라' if H[i]['ccceName'].startswith('신라') else '기타' for i in dp)
    save(out/'questions.json',questions)
    logs=[json.loads(p.read_text('utf8')) for p in sorted(D.glob('*.attempt'))]
    cost=[dict(id=r['heritage_id'],name=r['heritage_name'],model=r['model_name'],input=r['usage']['input_tokens'],output=r['usage']['output_tokens'],cached=r['usage']['input_token_details'].get('cache_read',0),created=r['usage']['input_token_details'].get('cache_creation',0),seconds=r['seconds'],cost='단가 미제공') for r in logs]
    write(out/'billing.csv',cost)
    summary=dict(processed=len(read(O/'processed.csv')),calls=len(logs),tokens={k:sum(r[k] for r in cost) for k in ('input','cached','created','output')},relations=Counter(r['relation'] for r in allrows),total=len(allrows),people=len(set(r['person_id'] for r in persons+pe)),events=sorted(set(r['event'] for r in he+pe)),persons=len(persons),he=len(he),pe=len(pe),disputes=len(dp),sources=Counter(r['source'] for r in allrows),pending=len(pending),comparison=Counter(r['scope']+' '+r['status'] for r in comparison),must=len(hits&keys),miss=sorted(hits-keys),incorrect=[k for k in keys if ref.get(k)=='must_not'],unlabeled=sorted(keys-set(ref)),gold=stats,kind_source_errors=[a['name'] for a in audit if not a['kind_ok'] or not a['source_ok']])
    save(out/'summary.json',summary)
    print(summary)
    print({k:v for k,v in questions.items() if k in ('C04','Q01','Q02','Q03')})
if __name__=='__main__':main(D/sys.argv[1])
