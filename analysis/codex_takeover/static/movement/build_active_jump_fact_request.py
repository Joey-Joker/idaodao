"""Bind fixed actor/cache/header layouts to saved native bytes; no game use."""
from pathlib import Path
import ast,hashlib,json,sys
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE/'static'))
ACTOR=281475032260659
SOURCES=('static/movement/read_native_locomotion_buffs.py','static/movement/read_jump_mount_state.py')


def build():
    import current_listen_static as native
    tree=ast.parse((CORE/SOURCES[1]).read_text(encoding='utf8'))
    value=next(ast.literal_eval(n.value)for n in ast.walk(tree)if isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='ACTOR'for t in n.targets))
    if value!=ACTOR or ACTOR>>48&15!=1:raise ValueError('Exact source-bound original type1 actor659')
    guards=[]
    for va,n in((0x19D58F0,0x6B),(0x1CFDF99,12),(0x1B1EB69,16),(0x1B1EE5C,20)):
        raw=native.rd(va,n)
        if len(raw)!=n:raise ValueError('Complete original native guard required')
        guards.append(dict(va=hex(va),size=n,bytes=raw.hex(),sha256=hashlib.sha256(raw).hexdigest()))
    return dict(schema='fixed-owned-active-jump-buff-facts-request-v1',read_only=True,actor=ACTOR,
        phases=['pre_jump','first_jump','second_jump','after_land'],buff_ids=[11010,11012,11013,19050],
        sources=[dict(path=p,sha256=hashlib.sha256((CORE/p).read_bytes()).hexdigest())for p in SOURCES],guards=guards,
        exe_sha256=hashlib.sha256(native.EXE_PATH.read_bytes()).hexdigest(),saved_text_sha256=hashlib.sha256(native.DUMP).hexdigest(),
        layout=dict(actor_cache_singleton_va='0x64396a0',type1_map_slot=1,active_vector_offset=0x3B8,
            pending_vector_examined=False,record_stride=0xB0,read_record_header=0x18,maximum_active_rows=128,
            record_fields=dict(buff=[0,4],source=[4,8],instance=[12,4],forever_raw=[16,1],expiry_raw=[17,4],stack=[21,2])),
        limits=dict(bytes=131072,seconds=10,hash_chain=64),
        policy='Only fixed currentMainPlayer RID identity and its active cache;no other Actor objects,Store,Portal,pending collection or native calls.')


if __name__=='__main__':
    p=Path(__file__).with_name('active_jump_fact_request.json');p.write_text(json.dumps(build(),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(hashlib.sha256(p.read_bytes()).hexdigest())
