from .stage08 import *
import ast,math
M=ROOT/'매핑_최신'
def table(name):
    with (M/(name+'.csv')).open(encoding='utf-8-sig') as f:return list(csv.reader(f))
def structured():
    base=next((ROOT/'준서님_최신자료_2차').rglob('적재_오준서.py'))
    tree=ast.parse(base.read_text(encoding='utf-8-sig'))
    cfg={s.targets[0].id:ast.literal_eval(s.value) for s in tree.body if isinstance(s,ast.Assign) and isinstance(s.targets[0],ast.Name) and s.targets[0].id in ('BUD_CATS','BUD_EXTRA','BUD_EXCLUDE','HAS_STATUE','NO_PERIOD')}
    period={r[0]:r[2] for r in table('시대_정리')[1:] if len(r)>2}
    ex={r['유산 id']:r['최종 시대'] for r in read(M/'유산별_예외.csv')}
    org={r[0]:r[3] for r in table('기관명_정리')[1:] if len(r)>7 and r[7]}
    orgs=lambda h,k:org.get(h[k].strip(),'').split(' + ')
    byname={h['ccbaMnm1']:h for h in H.values()}
    bud,temple,near,era,cent=[],defaultdict(lambda:defaultdict(list)),{},defaultdict(list),[]
    temples={r[0]:r[2] for r in table('사찰_정리') if len(r)>3 and r[3]=='지금 있는 곳'}
    types={r[1]:r[2] for r in table('불교_범위') if len(r)>3 and r[2] in ('탑','불상')}
    origin=byname['경주 첨성대']
    bell=byname['성덕대왕신종']
    for n,h in byname.items():
        path=[h[k].strip() for k in ('gcodeName','bcodeName','mcodeName','scodeName') if h[k].strip()]
        if n not in cfg['BUD_EXCLUDE'] and (set(path)&cfg['BUD_CATS'] or path[1:3]==['종교신앙','불교'] or n in cfg['BUD_EXTRA']):bud.append(h['ccmaName'])
        if h['ccmaName']=='국보' and '불국사' in orgs(h,'ccbaAdmin')+orgs(h,'ccbaPoss'):cent.append(n)
        x,y,a,b=map(math.radians,map(float,[h['longitude'],h['latitude'],origin['longitude'],origin['latitude']]))
        d=12742000*math.asin(math.sqrt(math.sin((y-b)/2)**2+math.cos(y)*math.cos(b)*math.sin((x-a)/2)**2))
        if 0<d<=500:near[n]=round(d,1)
        dyn=ex.get(h['id'],period.get(h['ccceName'].strip() or '(빈 값)'))
        if dyn and dyn not in cfg['NO_PERIOD']:era[dyn].append(h['mcodeName'])
        t=temples.get(h['id'])
        kind='불상' if n in cfg['HAS_STATUE'] else types.get(n)
        if t and kind:temple[t][kind].append(n)
    top=max(era,key=lambda d:len(era[d]))
    return dict(C01=Counter(bud),C02=cent,C03=near,C05=[top,len(era[top]),Counter(era[top])],
                Q04=[n for n,h in byname.items() if h!=bell and re.search(r'(?<!\d)8세기',h['ccceName']) and set(orgs(h,'ccbaAdmin'))&set(orgs(bell,'ccbaAdmin'))],
                Q05={t:v for t,v in temple.items() if len(v)==2})
