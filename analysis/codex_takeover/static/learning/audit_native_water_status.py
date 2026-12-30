"""Static original StatusWater enum/getter proof; no live access."""
from pathlib import Path
import contextlib,hashlib,json,sys
CORE=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(CORE/'static'))
import current_listen_static as n

def build():
    spans=[(0x1B1BCC7,0x31),(0x1B1DAAF,0x22),(0x1B203CD,0x10),(0x1B20459,0x5A),(0x1A44360,0x7C),(0x265DA19,0x3B)]
    d=dict(schema='original-water-status-native-proof-v1',read_only=True,saved_text_sha256=hashlib.sha256(n.DUMP).hexdigest(),
        status_name='StatusWater',status_enum=24,bit_mask=False,
        native_predicate='IsInStatus1B20380;StatusWater branch1B204A4 calls1A44360(actor,24)',
        layout=dict(actor_status_map_pointer='0x15a8',tree_root='0x18',sentinel='tree+0x8',child0='0x0',child1='0x8',node_key_i32='0x20',node_count_i32='0x24'),
        actor_base_proof='265DA22 loads complete MainPlayer world+130 into rdi;265DA2E..36 temporarily uses rdi+20 RID interface;265DA48 copies complete rdi to returned rsi,not rdi+20.1B203D5 looks up Actor,1B203DA rbx=rax,1B204A9 rcx=rbx unchanged.Thus15A8 is relative to complete MainPlayer root.',
        traversal='Signed lower_bound24:if key>=24 retain candidate and follow child+8;else retain prior candidate and follow child+0.Candidate exact key24 count>0:true.Valid empty tree or no exact key:false.Null/unreadable tree pointer:unknown in independent reader.',
        independent_reader='status_water_reader.js:explicit io read adapter;64 nodes/16KiB/4ms;readable-range and canonical aligned pointer checks,cycle/order guards,all read path bytes plus actor/world/RID rechecked;no native calls or writes.Caller must retain existing scene/map scope.',
        meaning='StatusWater is present iff actual actor status24 counter>0;not an independent terrain-height test.',
        native_getter_warning='1A443C3 calls16405C0 on absent key and may insert zero;do not call this native getter merely for sampling.',
        current_sample='TerrainBridge currently carries scene/actor/map/XYZ/z_factor only;its existing sample cannot establish StatusWater.',
        safe_future_extension='Only after owner unfreezes bridge:bounded read-only mirror of the existing tree on same scoped actor;no native call,no insertion;missing key=>false,unreadable/cycle/scopechanged=>unknown.',
        guards=[dict(va=hex(a),size=size,bytes=n.rd(a,size).hex(),sha256=hashlib.sha256(n.rd(a,size)).hexdigest())for a,size in spans])
    (HERE/'native_water_status_proof.json').write_text(json.dumps(d,indent=2),encoding='utf8')
    with(HERE/'native_water_status_proof.txt').open('w',encoding='utf8')as out,contextlib.redirect_stdout(out):
        for a,size in spans:n.dis(a,size)
    return d

if __name__=='__main__':print(build()['layout'])
