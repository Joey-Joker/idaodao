"""Fixed four IDs from original predicates, not runtime discovery."""
from pathlib import Path
import hashlib,json
CORE=Path(__file__).resolve().parents[2]
SOURCES=('static/learning/5aa04bf06ca9409c98864b9e1849ac20_common_client_roots.json',
         'static/movement/native_jump_full_rows.json')
IDS=(11010,11012,11013,19050)


def build():
    docs={p:json.loads((CORE/p).read_bytes())for p in SOURCES};evidence=[]
    rows=[r for r in docs[SOURCES[0]]['conditions']['rows']if r['id']==1101011]
    rows+=docs[SOURCES[1]]['rows']
    for row in rows:
        for name,fn in row['functions'].items():
            for frame in fn['frames']:
                for cell in frame['conditions']:
                    args=[v['value']for v in cell['arguments']]
                    if cell['operation_name']=='IsHaveBuff'and len(args)==10 and args[:2]==['EventSource','ID']and args[2].isdigit()and int(args[2])in IDS:
                        evidence.append(dict(skill=row['id'],callback=name,buff=int(args[2]),arguments=args,source_raw_sha256=row['raw_sha256']))
    if {r['buff']for r in evidence}!=set(IDS):raise ValueError('Four exact original source predicates required')
    return dict(schema='fixed-four-jump-stage-buff-request-v1',read_only=True,
        batches=[dict(name='stage_buffs',skill_ids=[],buff_ids=list(IDS))],expected_prefix={},
        predicate_evidence=evidence,sources=[dict(path=p,sha256=hashlib.sha256((CORE/p).read_bytes()).hexdigest())for p in SOURCES],
        limits=dict(bytes=1048576,seconds=10,chain_nodes=128,total_nodes=4096),
        static_definitions_only=True,active_buff_cache_read=False,serial_field=None,
        policy='Original static Buff template/9QS only;no current activation,serial,expiry or lifecycle inference.')


if __name__=='__main__':
    p=Path(__file__).with_name('jump_stage_buff_request.json');p.write_text(json.dumps(build(),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(hashlib.sha256(p.read_bytes()).hexdigest())
