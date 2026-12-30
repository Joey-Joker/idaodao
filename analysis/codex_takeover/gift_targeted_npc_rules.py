"""指定NPC节日礼物：保留原目标、完整奖励和已有地形交互检查。"""
import re

from gift_simple_rules import compile_simple
from native_purchase_store import PurchaseError

TARGETED_NPC_GIFTS = (2410005, 2410006, 2410008, 2410009, 2410010,
                      2410011, 2410012, 2410013, 2410014, 2410033,
                      2410034, 2410035, 2410036, 2410037)


def compile_targeted(row,items,bindings,money_limits):
    match=re.fullmatch(r'if\s+CheckNpcType\((\d+),0\)~=true then LuaSendNotice\("([^"]*)"\); else return true end',row['condition'])
    if match is None or(row['preprocess'],row['skill'],row['batch_max'],row['extra_type'])!=(3,0,1,0):
        raise ValueError('Original targeted NPC gift changed')
    rule=compile_simple(dict(row,condition='',preprocess=0),items,bindings,money_limits=money_limits)
    rule.update(condition=row['condition'],preprocess=3,npc_gift_target=int(match[1]),npc_gift_notice=match[2])
    return rule


def apply_rules(doc):
    from pathlib import Path
    import json

    root = Path(__file__).resolve().parent
    rows = json.loads((root / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((root / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((root / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    limits = json.loads((root / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
    bindings = {int(key): value['binding'] for key, value in policies.items()}
    for template_id in TARGETED_NPC_GIFTS:
        key = str(template_id)
        rule = compile_targeted(rows[key], items, bindings, limits)
        doc['items'][key] = rule
        doc['unsupported'].pop(key, None)


def worlds():
    import json
    from pathlib import Path
    from gift_inventory_rules import resources
    from static.dungeons.build_all_entry_world import merge_world_catalog

    existing = {int(mid): (manifest, dict(npcs={}))
                for mid, manifest in resources()['targeted_npc_worlds'].items()}
    local = json.loads((Path(__file__).resolve().parent /
                        'static/gifts/offline_targeted_npc14_20261207.json').read_bytes())
    return merge_world_catalog(existing, {
        int(mid): (manifest, dict(npcs={})) for mid, manifest in local['worlds'].items()})


def check_target(context,request,row):
    if context is None:raise PurchaseError('npc_gift_session_context_missing')
    state=context.active[2].store.state
    if(request['target_type']!=1 or not context.scene_ready or state.travel['pending']or state.powers[0][0]<=0):
        raise PurchaseError(row['npc_gift_notice'])
    point=context.npcs.interaction_point(int.from_bytes(request['target'],'big'))
    if point is None or point['template_id']!=row['npc_gift_target']:
        raise PurchaseError(row['npc_gift_notice'])
