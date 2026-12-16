"""Read-only validation against the offline loader helpers. Never calls --load."""
from .final08 import *
from .run08 import F
import runpy
def check(out):
    loader=next((ROOT/'준서님_최신자료_2차').rglob('적재_2차_틀.py'))
    api=runpy.run_path(str(loader),run_name='check_only')
    for name,digest in json.loads((F/'sha256.json').read_text()).items():
        assert hashlib.sha256((F/name).read_bytes()).hexdigest()==digest
    assert {r['id'] for r in read(O/'processed.csv')}=={i for i,h in H.items() if (h['content'] or '').strip()}
    hp,he,pe,ds=[read(out/(k+'_relations.csv')) for k in ('heritage_person','heritage_event','person_event','heritage_dispute')]
    assert list(hp[0])==COL
    rows=hp+he+pe+ds
    seen=set()
    for r in rows:
        i=r['heritage_id']
        s=r.get('source_heritage_id',i)
        assert i in api['HID'] and api['HID'][i]['ccbaMnm1']==r['heritage_name']
        assert starter_ok(r['evidence'],H[s]['content']) and api['in_content'](api['HID'][s],r['evidence'])
        for e in json.loads(r.get('evidence_more') or '[]'):assert starter_ok(e,H[s]['content'])
        k=(i,r['relation'],r.get('person_name'),r.get('event'))
        assert k not in seen
        seen.add(k)
    assert all(r['rel'] in api['ROLE_REL'].values() for r in he)
    assert all(r['person_id']==person_id(r['person_name']) for r in pe)
    assert all(not r['selected'] or r['selected']=='[]' for r in read(out/'merge_review_full.csv') if r['decision']=='hold')
    assert all(r['auto_load']=='False' for r in read(out/'merge_review_full.csv'))
    assert not ({key(r) for r in hp}&{key(r) for r in read(out/'pending.csv')})
    names={r['name'] for r in api['persons']()}
    persons={r['person_name'] for r in hp+pe}
    data=dict(checked=len(rows),starter=len(rows),loader_evidence=len(rows),unique=len(seen),heritages=len({r['heritage_id'] for r in rows}),existing_persons=len(names),additional_persons=sorted(persons-names),same_preloaded=len(names&persons),linked_person_events=len({(r['person_name'],r['event']) for r in pe}),people_only=len({r['person_name'] for r in hp}),event_roles=Counter(r['event'] for r in pe),scoped_pairs=len({key(r) for r in hp if r['person_name'] in names}),direct_import=False,neo4j=False)
    save(out/'compatibility.json',data)
    print({k:v for k,v in data.items() if k!='additional_persons'})
    print('ref23',Counter((r['label'],r['present']) for r in read(out/'audit23.csv')))
    print('processor',Counter(r['decision'] for r in read(out/'merge_review_full.csv')))
if __name__=='__main__':check(D/sys.argv[1])
