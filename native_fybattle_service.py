"""现有导航、实际会话与馥郁原生物品处理的连接。"""
from copy import deepcopy
from secrets import randbelow
from hashlib import sha256
import re
import struct

from native_fybattle_backend import LiveBackend, SECTION, resources
from native_fybattle_lifecycle import scenes, initialize, is_context
from native_fybattle_packets import resources as item_resources
from native_fybattle_transfer import Transfers, base_item
from native_fybattle_use import Use
from native_fybattle_item_uses import CURRENCY_ITEMS, resources as use_resources
from native_fybattle_identify import resources as identify_resources
from native_fybattle_equipment import Equipment, resources as equipment_resources, active_signature
from native_purchase_store import PurchaseError
from native_system_chat import build_system_chat


class Service:
    def __init__(self, coordinator, emit, *, profile_hooks=None):
        self.c, self.emit = coordinator, emit
        self.mall = coordinator.active[2]
        self.backend = LiveBackend(self.mall.store, randbelow, expiry_by_template={}, nonce=coordinator.session_nonce)
        self.use = Use(self.backend, coordinator.role, coordinator.session_nonce, emit, money_sync=self.mall.money)
        self.transfers = Transfers(self.backend, coordinator.session_nonce, emit)
        self.equipment = Equipment(self)
        from native_fybattle_bounties import Bounties
        self.bounties = Bounties(self)
        from native_fybattle_crafting import Crafting
        self.crafting = Crafting(self)
        from native_fybattle_talents import Talents
        self.talents = Talents(self)
        from native_fybattle_imprints import Imprints
        self.imprints = Imprints(self)
        from native_fybattle_combat import Combat
        self.combat = Combat(self)
        self.profile_hooks = profile_hooks
        if profile_hooks is not None:
            coordinator.travel.fybattle_profile = self

    def prepare_profile(self, proposed):
        if self.profile_hooks is None:
            return None
        profile, packets = self.profile_hooks[0](proposed)
        packets.extend(self.combat.prepare_profile(profile, proposed))
        return profile, packets

    def prepare_transition_profile(self, previous, proposed):
        if active_signature(previous) == active_signature(proposed):
            return None
        return self.prepare_profile(proposed)

    def install_profile(self, prepared):
        if prepared is not None:
            self.mall._restore()
            self.profile_hooks[1](prepared[0])

    def enter(self, map_id, command_id):
        if type(command_id) is not str or re.fullmatch('[0-9a-f]{32}', command_id) is None:
            raise PurchaseError('缺少本人离线导航指令')
        matches = [s for s in scenes().values() if s['map_id'] == map_id]
        if not matches:
            return self.c.instances.enter_offline(map_id, command_id)
        if len(matches) != 1:
            raise PurchaseError('馥郁场景映射不唯一')
        scene = matches[0]
        store = self.mall.store
        if (not self.c.expanded or not self.c.instances.gameplay or not self.c.scene_ready
                or self.c.role['actor_id'] != store.actor):
            raise PurchaseError('缺少本地角色真实场景')
        if self.c.role['level'] < scene['minimum_level']:
            raise PurchaseError('馥郁活动原等级要求101级')
        if store.state.travel['pending'] is not None or store.state.travel['instance'] is not None:
            raise PurchaseError('请先退出当前实例并等待加载完成')
        if store.state.powers[0][0] <= 0:
            raise PurchaseError('无法在死亡状态进入馥郁场景')
        target = deepcopy(scene['location'])
        token, context = self.c.instances._reservation(scene['plane_id'], target,
            b'offline-fybattle-enter:' + command_id.encode('ascii'))
        def prepare(proposed):
            initialize(proposed, context)
        packets = self.c.travel.change_instance(target, context, token, prepare_entry=prepare)
        self.emit('offline_fybattle_enter', actor=store.actor, map_id=map_id, instance=context['id'])
        return packets

    def handle_request(self, mid, inner, *, command_id=None):
        packets = self.combat.handle_request(mid, inner)
        if packets is not None:
            return packets
        packets = self.equipment.handle_request(mid, inner, command_id=command_id)
        if packets is not None:
            self.mall._restore()
            return packets
        packets = self.transfers.handle_request(mid, inner, command_id=command_id)
        if packets is not None:
            self.mall._restore()
            return packets
        return self.use.handle_request(mid, inner, command_id=command_id)

    def poll(self):
        return self.combat.poll()

    def arrival_packets(self):
        packets = self.c.travel.fybattle_packets
        self.c.travel.fybattle_packets = []
        return packets

    def portal_entries(self):
        return [dict(map_id=s['map_id'], name=s['raw_plane']['attributes']['Designer_Remark']) for s in scenes().values()]

    def describe(self, entry):
        scene = next(s for s in scenes().values() if s['map_id'] == entry['map_id'])
        return dict(map_id=scene['map_id'], name=entry['name'], mode='馥郁礼包离线场景', scope='离线导航',
            minimum_level=scene['minimum_level'], requirements='原活动等级101级；需实际持有礼包；加载完成后开始',
            boss_count=0, available=True, content_note='支持专用容器、原50种开箱、56种鉴定、165条打造、25条商店、64天赋批量学习、材料出售和商人悬赏',
            rules='保留原43奖池、等级、权重、绑定和冷却；璇玑铃每600秒一个周期；离场销毁15种临时铃。\n'
                  '本批20种DATE无明确截止可用，有明确截止严格到期；专用装备仅在本场景提供属性，武器技能和后继战斗仍待接通。')

    def snapshot(self):
        context = self.mall.store.state.travel['instance']
        if not is_context(context) or context['phase'] != 'active' or self.mall.store.state.travel['pending'] is not None:
            return None
        state = self.backend._state()
        layouts = item_resources()['containers']
        result = dict(phase=state['phase'], wallets={k: str(v) for k, v in state['wallets'].items()},
                      partner_tokens=str(self.mall.store.state.wallets.get('partner_tokens', 0)), containers=[], ordinary=[])
        for name, layout in layouts.items():
            rows = state['containers'].get(name, [])
            cid = layouts[name]['wire_id']
            result['containers'].append(dict(name=name, wire_id=cid, capacity=layouts[name]['capacity'],
                items=[dict(row, guid=str(row['guid']), name=resources()['item_catalog'][str(row['template_id'])]['name'],
                            sell_price=use_resources()['materials'].get(str(row['template_id']), {}).get('unit_price', 0),
                            wearable_slots=equipment_resources()['equipment'].get(str(row['template_id']), {}).get('row', {}).get('allowed_slots', []),
                            openable=name == 'bag' and (str(row['template_id']) in resources()['sources'] or str(row['template_id']) in identify_resources()['wrappers'] or row['template_id'] in CURRENCY_ITEMS)) for row in rows]))
        for item in self.mall.store.state.items:
            if item.container == 2 and base_item(item):
                result['ordinary'].append(dict(template_id=item.template_id, slot=item.position, count=item.count,
                    name=resources()['item_catalog'][str(item.template_id)]['name']))
        from native_fybattle_bounties import board, resources as bounty_resources
        from native_fybattle_crafting import resources as craft_resources, level, progress
        craft=craft_resources()
        result['craft_level']=level(state)
        result['bounty_total']=progress(state)['bounties']
        result['crafts']=[dict(id=row['id'],name=craft['items'][str(row['target'])]['catalog']['name'],
            level=row['level'],cost=row['cost'],materials=[dict(id=tid,count=count,
                name=craft['items'][str(tid)]['catalog']['name'],
                held=sum(r['count'] for r in state['containers']['bag'] if r['template_id']==tid
                         and (not r['expire_time'] or int(self.mall.store.wall_clock())<r['expire_time'])))
                for tid,count in row['materials']]) for row in craft['crafts'].values()]
        result['shop_offers']=[dict(id=row['id'],name=craft['items'][str(row['target'])]['catalog']['name'],
            cost=row['cost'],currency=row['currency'],shops=row['shops']) for row in craft['shops'].values()]
        from native_fybattle_talents import resources as talent_resources, learned,BOOKS
        known=set(learned(state))
        from native_fybattle_talents import effect_status as talent_effect_status
        result['talents']=[dict(id=row['id'],name=row['name'],level=row['level'],description=row['description'],
            cost=row['materials'][0][1],requirements=row['requirements'],learned=row['id']in known,
            available=set(row['requirements'])<=known,effect_status=talent_effect_status(row['id']))
            for row in talent_resources()['talents'].values()]
        now=int(self.mall.store.wall_clock())
        result['talent_books']=sum(r['count'] for r in state['containers']['bag'] if r['template_id']==10510730
            and (not r['expire_time'] or now<r['expire_time']))+sum(i.count for i in self.mall.store.state.items
            if i.container==2 and i.template_id in BOOKS and (not i.expire_time or now<i.expire_time))
        from native_fybattle_imprints import resources as imprint_resources,effect_status
        selected=set(state.get('imprints',{'selected':[]})['selected'])
        active_local=self.c.profile.get('_fybattle_local',{})
        pending=set(active_local.get('imprint_pending',()))
        result['imprints']=[]
        for row_id,row in imprint_resources()['rows'].items():
            result['imprints'].append(dict(id=row_id,name=row['name'],group=row['belongGroupId'],part=row['belongPartId'],
                quality=int(row['quality']),description=row['desc'],group_name=row['groupName'],selected=row_id in selected,
                effect_status='pending_gameplay' if row_id in pending else effect_status(row_id)))
        result['bounties'] = []
        for entry in board(state, int(self.mall.store.wall_clock())):
            task = bounty_resources()['tasks'][str(entry['task_id'])]
            result['bounties'].append(dict(entry, material_id=task['submit'],
                material_name=resources()['item_catalog'][str(task['submit'])]['name'], count=task['count'],
                held=sum(row['count'] for row in state['containers']['bag'] if row['template_id'] == task['submit']
                         and (row['expire_time'] == 0 or int(self.mall.store.wall_clock()) < row['expire_time'])),
                money=task['money'], rewards=[dict(name=bounty_resources()['reward_items'][str(tid)]['catalog']['name'],
                                                   count=count) for tid, count in task['rewards']]))
        return result

    def portal_command(self, command):
        if type(command['command_id']) is not str or re.fullmatch('[0-9a-f]{32}', command['command_id']) is None:
            raise PurchaseError('馥郁导航指令编号无效')
        context = self.mall.store.state.travel['instance']
        if not is_context(context) or context['session'] != self.c.session_nonce:
            raise PurchaseError('当前不在本人馥郁场景')
        if command['operation']=='fy_learn':
            if 'ids'not in command:
                raise PurchaseError('缺少批量天赋节点')
            request=dict(operation='fy_learn',instance_id=context['id'],ids=deepcopy(command['ids']))
            token=sha256(b'fybattle.talents'+self.c.session_nonce.encode()+context['id'].to_bytes(8,'big')
                +command['command_id'].encode('ascii')).hexdigest()
            self.talents.learn(request,token)
            return self.backend.last_packets
        if command['operation']=='fy_imprint_select':
            if 'ids'not in command:
                raise PurchaseError('缺少印记配置')
            from native_fybattle_imprints import validate_command_ids
            request=dict(operation='fy_imprint_select',instance_id=context['id'],ids=validate_command_ids(command['ids']))
            token=sha256(b'fybattle.imprints'+self.c.session_nonce.encode()+context['id'].to_bytes(8,'big')
                +command['command_id'].encode('ascii')).hexdigest()
            self.imprints.select(request,token)
            return self.backend.last_packets
        if command['operation'] in ('fy_craft','fy_buy','fy_exchange'):
            fields={'fy_craft':{'craft_id','quantity'},'fy_buy':{'offer_id','quantity'},'fy_exchange':{'amount'}}[command['operation']]
            if not fields <= command.keys():
                raise PurchaseError('缺少馥郁打造购买指令字段')
            request=dict(operation=command['operation'],instance_id=context['id'],**{k:command[k] for k in fields})
            token=sha256(b'fybattle.consumer'+self.c.session_nonce.encode()+context['id'].to_bytes(8,'big')
                +command['command_id'].encode('ascii')).hexdigest()
            self.crafting.execute(request,token)
            return self.backend.last_packets
        if command['operation'] == 'bounty':
            from native_fybattle_packets import require_context
            state = self.backend._state()
            require_context(self.mall.store.state.travel, state, self.c.session_nonce)
            if (type(command['task_id']) is not int or type(command['progress']) is not int
                    or type(command['shop']) is not int or type(command['day']) is not str):
                raise PurchaseError('馥郁悬赏指令字段无效')
            request = dict(operation='bounty', instance_id=context['id'],
                           **{k:command[k] for k in ('task_id', 'progress', 'day', 'shop')})
            token = sha256(b'fybattle.bounty\0'+self.c.session_nonce.encode()+context['id'].to_bytes(8, 'big')
                           +command['command_id'].encode('ascii')).hexdigest()
            self.bounties.complete(request, token)
            return self.backend.last_packets
        if command['operation'] == 'sell':
            sales = command['sales']
            if type(sales) is not list or not 1 <= len(sales) <= 40:
                raise PurchaseError('请选择1至40堆本人行囊材料')
            for entry in sales:
                if (type(entry) is not dict or set(entry) != {'guid', 'count'}
                        or type(entry['guid']) is not str or re.fullmatch('[1-9][0-9]{0,19}', entry['guid']) is None
                        or int(entry['guid']) >= 2**64 or type(entry['count']) is not int or not 1 <= entry['count'] <= 65535):
                    raise PurchaseError('馥郁出售条目无效')
            token = sha256(b'fybattle.sell\0' + self.c.session_nonce.encode() + context['id'].to_bytes(8, 'big')
                           + command['command_id'].encode('ascii')).hexdigest()
            result = self.use.item_uses.sell(instance_id=context['id'],
                sales=[dict(source_guid=int(row['guid']), count=row['count']) for row in sales], token=token)
            self.emit('fybattle_materials_sold', actor=self.mall.actor, stacks=len(result['sales']), amount=result['amount'])
            return [*self.backend.last_packets, build_system_chat(f"出售{len(result['sales'])}堆材料，获得{result['amount']}馥郁令。", server_time=int(self.mall.store.wall_clock()))]
        sequence = int(command['command_id'][:8], 16) & 0x7fffffff
        if command['operation'] == 'open':
            body = struct.pack('>BBHBIHHHi', 3, command['container'], command['slot'], 0, 0, 1, 0, 0, sequence)
        else:
            body = struct.pack('>BBHBHHi', 1, command['source'], command['source_slot'], command['destination'],
                command['destination_slot'], command['count'], sequence)
        inner = struct.pack('>IIIIQI', 28+len(body), 0x3e80, sequence, 0, self.mall.actor, 0x3e80) + body
        return self.handle_request(0x3e80, inner, command_id=command['command_id'])
