"""只生成5盒统一绑定产出的离线方案；不接入运行目录、不改角色。"""
from pathlib import Path
import copy,hashlib,json,re,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from gift_cached_random_rules import compile_cached

IDS=(1001548,1001877,2490151,2490610,2490611)
DEST=ROOT/'static/gifts/bound_cached_proposal_20261112.json'


def prepare():
    paths=['static/gifts/item_gift_rows.json','static/mall/item_catalog.json','static/mall/original_resource_audit_20261111.json',
           'gift_cached_random_rules.py','static/gifts/prepare_bound_cached_proposal_20261112.py']
    rows=json.loads((ROOT/paths[0]).read_bytes())['items'];items=json.loads((ROOT/paths[1]).read_bytes())['items']
    original=json.loads((ROOT/paths[2]).read_bytes());rules={}
    for tid in IDS:
        row=rows[str(tid)];audit=copy.deepcopy(original)
        pools=set(map(int,re.findall(r'LuaActorUseRandomBox\((\d+)\)',row['other_effect'])))
        for pool in audit['npc_drop_client']['matches']:
            if pool['id']in pools:
                raw=bytearray.fromhex(pool['raw_hex']);raw[0x38]=1;pool['raw_hex']=raw.hex()
        rule=compile_cached(row,items,audit)
        rule['binding_override']='offline_force_bound_pending_user_choice'
        rule['policy']='Offline proposal: every reward is bound. Original item counts, group chances and relative weights are preserved; original conditional binding is not reproduced.'
        rules[str(tid)]=rule
    return dict(status='prepared_not_enabled',production_changed=False,requires_binding_preference=True,rules=rules,
                source_hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()for p in paths})


if __name__=='__main__':
    doc=prepare();DEST.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(status=doc['status'],boxes=len(doc['rules']),choices=sum(len(g['choices'])for r in doc['rules'].values()for p in r['cached_pools']for g in p['groups'])),ensure_ascii=False))
