"""原区域放灯道具：奖励与截止先保存，再发布动作和第6共享冷却。"""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json
import struct

from native_purchase_store import PurchaseError

SOURCE = Path(__file__).resolve().parent / 'static/gifts/region_item_skills_20261206.json'
SOURCE_SHA256 = 'd8cf18f5ba817f6a56089d5281a5d70d6d6fa6daef3e855d998b03a01a1ae249'


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('Original region item skills changed')
    return json.loads(raw)


def apply_rules(doc):
    from gift_simple_rules import compile_simple
    data = resources()
    root = SOURCE.parents[2]
    rows = json.loads((root / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((root / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((root / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    limits = json.loads((root / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
    bindings = {int(k):v['binding'] for k,v in policies.items()}
    for key in data['active_source_ids']:
        original = data['items'][key]
        if rows[key] != original['row'] or policies[key] != original['policy']:
            raise ValueError('Original region item source changed:' + key)
        row = original['row']
        rule = compile_simple(dict(row,skill=0,condition=''),items,bindings,money_limits=limits)
        expected = data['expected_rules'][key]
        rule.update(condition=row['condition'], item_skill=row['skill'], required_region=expected['required_region'])
        if rule != expected:
            raise ValueError('Original region item rule changed:' + key)
        doc['items'][key] = rule
        doc['unsupported'].pop(key,None)


class RegionItemSkills:
    def __init__(self,coordinator,manager,mall,clock):
        self.c = coordinator
        self.manager = manager
        self.mall = mall
        self.clock = clock
        self.restore()

    def restore(self):
        data = resources()
        ready = self.mall.store.state.gift_ready_at
        deadline,source = max((ready.get(int(k),0),int(k)) for k in data['active_source_ids'])
        now = self.clock()
        if deadline <= now:return
        until = deadline if self.clock is self.manager.clock else self.manager.clock() + deadline - now
        key = (self.mall.actor,6)
        if until <= self.manager.cooldowns.get(key,0):return
        self.manager.cooldowns[key] = until
        self.manager.shared_group_records[key] = (until,30000)
        self.manager.shared_group_sources[key] = (data['items'][str(source)]['row']['skill'],until,30000)

    def prepare(self,draft,row,request,batch,bound):
        from cooldown_protocol import CooldownRow,build_cooldown_instance
        from identity_fishing_regions import contains_row,plane_eligible
        from native_items import build_result,build_used
        from skill_protocol import build_cast_visual_probe
        c = self.c
        store = self.mall.store
        required = row['required_region']
        if (not c.scene_ready or c.travel is None or c.travel.deadline is not None
                or c.travel.terrain is None or store.state.travel['pending'] is not None
                or c.travel.location['map_id'] != required['map_id'] or not plane_eligible(0,c.instance_id)):
            raise PurchaseError(required['notice'])
        scope = (self.mall.actor,required['map_id'],c.npcs.scene,c.instance_id)
        sample = c.travel.terrain.player_sample(scope[2],scope[0],scope[1])
        if sample is None:raise PurchaseError('暂时无法确认放灯位置。')
        areas = resources()['regions'][str(required['area_id'])]
        if not any(contains_row(area,tuple(int(v) for v in sample['position'][:2])) for area in areas):
            raise PurchaseError(required['notice'])
        battle = sample.get('native_status',{}).get('battle',{})
        if battle.get('known') is not True:raise PurchaseError('暂时无法确认角色是否处于战斗。')
        if store.state.powers[0][0] <= 0:raise PurchaseError('重伤状态无法放灯。')
        skill = resources()['skills'][str(row['item_skill'])]
        entry = c.active[0].entry_skills
        state = entry.fresh_state(scope)
        try:entry.check(skill,state,dict(scope=scope,battle=battle['value'],powers=store.state.powers))
        except ValueError as error:
            if str(error) != 'original_NeedsStatusFunc_blocked':raise
            raise PurchaseError('战斗中无法放灯。') from error
        if self.manager.clock() < self.manager.cooldowns.get((self.mall.actor,6),0):
            raise PurchaseError('放灯动作尚在共享冷却。')
        source = row['id']
        reply = self.mall.snapshot_packets(draft)
        if row['wallet_grants']:
            money = bytearray(self.mall.money())
            struct.pack_into('>Q',money,28,draft.wallets['bound_silver'])
            reply.append(bytes(money))
        reply.extend((build_cast_visual_probe(skill['id'],self.mall.actor,0,routine=0x101),
            build_cooldown_instance([CooldownRow(2,source,30000,30000),
                CooldownRow(1,skill['group_at8'],30000,30000),CooldownRow(0,6,30000,30000)]),
            build_used(source,batch,bound),build_result(request['action'],0,source,request['callback'])))
        return reply
