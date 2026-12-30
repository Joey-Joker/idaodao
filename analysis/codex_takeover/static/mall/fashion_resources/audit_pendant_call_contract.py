"""Bounded original client carrier inspection; no Table.bin search or execution."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
TERMS=('RespawnMonsterByTarget','CallPendantMonster','RespawnMonster','PendantMonster')
FILES=('XVersion/WuXia_Client_dx12.exe','XVersion/WuXia_Client_dx12Base.dll',
    'WuXia_Client_x64.exe','WuXia_Client_x64Base.dll','analysis/protect/out/client_text_nr2.bin')

def main():
    carriers=[]
    for name in FILES:
        p=ROOT/name;raw=p.read_bytes();terms=[]
        for term in TERMS:
            hits=[]
            for encoding in('ascii','utf-16-le'):
                needle=term.encode(encoding);start=0
                while(off:=raw.find(needle,start))>=0:
                    hits.append(dict(encoding=encoding,offset=off,context_hex=raw[max(0,off-24):off+len(needle)+40].hex()))
                    start=off+len(needle)
            terms.append(dict(term=term,hits=hits))
        carriers.append(dict(path=name,size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),terms=terms))
    birth=HERE/'c62a418f21b64bfc8f1b2cf24847d83c_pendant_birth_resources.json'
    data=json.loads(birth.read_bytes())
    child=next(r for r in data['conditions']['skills']['rows']if r['id']==20200830)
    operations=[o for f in child['functions']['LogicFunc']['frames']for o in f['operations']]
    rows=[dict(operation=o['operation_name'],arguments=[{k:a[k]for k in('index','flag','value')}for a in o['arguments']])for o in operations]
    result=dict(schema='original-pendant-call-carrier-audit-20261112-v1',read_only=True,static_only=True,
        scope='Four original current/old native client files plus existing current saved code dump; no tablebin rescan.',
        carriers=carriers,respawn_rows=rows,source=dict(path=str(birth.relative_to(ROOT)),sha256=hashlib.sha256(birth.read_bytes()).hexdigest()),
        known_contract=[
            'Current21argument vectors retain value/index/QS flag only; parameter names and enum-domain names are absent from these retained records.',
            'All three operations agree at arg4=120 and differ at arg6=120/210/180, arg8=250/200/240, arg10=130/205/160.',
            'Current root CallPendantMonster14argument contract was not recovered by this audit.',
            'Original child BornEvent AddBuff299900ms is a Buff persistence field, not proof of entity lifetime or Call arg4 units.'],
        boundary='Absence of literal strings from inspected files/dump does not prove no encrypted/indirect/native-server implementation exists.')
    p=HERE/'pendant_call_carrier_audit_20261112.json'
    with p.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(p),hits=[(r['path'],[(t['term'],len(t['hits']))for t in r['terms']])for r in carriers]),ensure_ascii=False))

if __name__=='__main__':main()
