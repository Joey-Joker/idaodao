"""魂渊离线宿主：真实20501转场、十波NPC、原生伤害事务与实物领奖。

本地编队复用runtime.json的守卫2694222/剑锋2698004，九波各一守卫、
末波一首领，入口附近布点由真实terrain回执定高。非原服编队/专属机制。
43CD..43D4字段名称见tmp/ylg_scripts/ylg_wire_schema.json；完整字节
codec尚未验明，当前不分派native请求。GM调用query/challenge/claim/quit。
后三者返回(result字典, packets列表)，request_id使用现有GM操作编号。

共享接线：native_dungeon_units.prepare_death在普通掉落前分派本模块；
travel_state允许instance.hunyuan并调用validate_context；转场入场回滚和
断线返城在清instance之前调用prepare_departure(草稿, 原实例)。后者与
Travel现有体力退款共用一次Store，不能在退款提交之后再清current_run。
"""
import copy
import hashlib
import math
import struct
import time
import uuid

from native_dungeon_runtime import DungeonRuntime, actor_id
from native_dungeon_damage import DamageRejected
from native_dungeon_packets import build_unit_powers
from native_purchase_store import transaction_lock, token as validate_token
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from yulingong_catalog import resources
from yulingong_combat import apply_npc_row as combat_row
from yulingong_state import ensure_local, initial as initial_progress
import yulingong_hunyuan as rules


QUERY, CHALLENGE, QUIT, REWARD = 0x43CD, 0x43CF, 0x43D1, 0x43D3
REQUESTS = frozenset()
MAP_ID = 20501
# Data.Table.TransferTable_91935823.xml: TransferId20501, PosX/Y,Direction.
ENTRY = dict(map_id=MAP_ID, x=53000, y=51000, z=0, layer=0,
             direction=math.radians(200))


def instance(context):
    return bool(context and 'hunyuan' in context
                and context['map_id'] == context['plane_id'] == MAP_ID)


def validate_context(value, context):
    """供共享存档边界调用；不分配或迁移共享存档版本。"""
    if (type(value) is not dict or value.keys() != {'layer', 'drop_index', 'result'}
            or type(value['layer']) is not int or not 1 <= value['layer'] <= rules.MAX_LAYER
            or type(value['drop_index']) is not int or not 0 <= value['drop_index'] <= 3
            or context['map_id'] != MAP_ID or context['plane_id'] != MAP_ID
            or value['result'] not in (None, 'win', 'training', 'loss')
            or (value['result'] is None) != (context['phase'] != 'complete')
            or value['result'] == 'training' and value['drop_index'] != 0
            or value['result'] == 'win' and value['drop_index'] == 0):
        raise ValueError('魂渊实例层号、模式或结果错误')
    modes = rules.drop_options(value['layer'], now=context['created'])
    if value['drop_index'] >= len(modes) or not modes[value['drop_index']]['enabled']:
        raise ValueError('魂渊实例倍率尚未解锁')
    planned = {actor_id(context['id'], n) for n in range(1, rules.WAVES + 1)}
    if (not set(context['dead']) <= planned
            or not set(context['hp']) <= {str(n) for n in planned}
            or value['result'] in ('win', 'training') and set(context['dead']) != planned):
        raise ValueError('魂渊实例含非本场十波战斗记录')


def prepare_departure(proposed, context):
    """context须属于草稿；同事务结束挑战，不自行退体力或修改原Store。"""
    if not instance(context):
        return False
    changed = rules.finish_failure(proposed, instance_id=context['id'])['changed']
    if context['phase'] != 'complete':
        context['phase'] = 'complete'
        context['hunyuan']['result'] = 'loss'
        changed = True
    return changed


def prepare_failure(proposed):
    return prepare_departure(proposed, proposed.travel['instance'])


def prepare_death(owner, proposed, node, rng=None, *, root=None, at=None):
    """只接真实伤害先落草稿HP=0的死亡事件；不走普通副本掉落。"""
    from native_dungeon_units import target

    context = proposed.travel['instance']
    if (not instance(context) or not owner.active() or context['phase'] != 'active'
            or owner.context['id'] != context['id'] or owner.context['phase'] != 'active'
            or proposed.powers[0][0] <= 0 or target(owner, node['actor']) is not node
            or node['hp'][0] <= 0 or context['hp'][str(node['actor'])][0] != 0):
        raise ValueError('魂渊死亡事件不属于当前真实击杀')
    run = proposed.travel['yulingong']['local']['hunyuan']['current_run']
    if (run is None or run['instance_id'] != context['id']
            or node['actor'] not in run['waves'][run['wave']]
            or node['actor'] in context['dead']):
        raise ValueError('魂渊死亡事件不属于当前波次')
    context['dead'].append(node['actor'])
    if not set(run['waves'][run['wave']]) <= set(context['dead']):
        return
    if run['wave'] < rules.WAVES - 1:
        rules.advance_wave(proposed)
    else:
        result = rules.record_victory(proposed, now=int(owner.store.wall_clock()))
        context['phase'] = 'complete'
        context['hunyuan']['result'] = 'training' if result['training'] else 'win'


def battle_rows(context):
    """明确本地编队；每一波都有独立真实actor，不改原资源。"""
    rows = []
    for wave in range(rules.WAVES):
        scene, template = ('43004', 2698004) if wave == 9 else ('43001', 2694222)
        source = resources()['maps']['1'][scene]['npcs'][str(template)]
        attrs = dict(source['attributes'])
        attrs.update(nMAX_DINGLI='0', dwGang='9', dwAttitude='3', nAlertRange='1000')
        row = dict(boss_id=wave + 1, template_id=template, name=attrs['szName'],
                   level=int(attrs['nLevel']), max_hp=int(attrs['nMAX_HP']),
                   position=dict(x=53400, y=51000, layer=0), skills=[],
                   original_definition=dict(attributes=attrs), basic_attack_skill=62105)
        rows.append(rules.apply_npc_row(combat_row(row), context['hunyuan']))
    return rows


class HunyuanDungeon(DungeonRuntime):
    def __init__(self, coordinator, terrain, emit, *, clock=time.monotonic, rng=None):
        super().__init__(coordinator, terrain, emit, clock=clock, rng=rng,
                         supported_maps=(MAP_ID,), content_provider=lambda mid: {
                             'bosses': battle_rows(self.context)})

    def active(self):
        return instance(self.context) and super().active()

    def scene_loaded(self, map_id):
        self.reset()
        if map_id != MAP_ID or not instance(self.context):
            return []
        self.instance = self.context['id']
        self.scene = self.c.npcs.scene
        self.reference_run_started = self.clock()
        self.rows = battle_rows(self.context)
        while self.index < len(self.rows) and actor_id(self.instance, self.index + 1) in self.context['dead']:
            self.index += 1
        return [self._camp(), *self._notice('本地魂渊：九波守卫加一波首领，逐层挑战；通层后领取实物奖励。')]

    def _reward_poll(self):
        # 魂渊只在REWARD事务发放；不消费其他副本遗留的奖励日志。
        return []

    def _commit(self, proposed, *, after_store=None, resetting_encounter=False):
        context = proposed.travel['instance']
        if instance(self.context) and instance(context) and context['id'] == self.instance:
            if self.context['phase'] == 'complete' and context != self.context:
                raise DamageRejected('hunyuan_ended')
            if context['phase'] == 'active' and proposed.powers[0][0] <= 0:
                prepare_failure(proposed)
        return super()._commit(proposed, after_store=after_store,
                               resetting_encounter=resetting_encounter)

    def _spawn(self, row, ground, *, reset_health=False, store_draft=None):
        if self.context['phase'] != 'active':
            raise ValueError('魂渊挑战已经结束')
        proposed = copy.deepcopy(self.store.state if store_draft is None else store_draft)
        context = proposed.travel['instance']
        run = proposed.travel['yulingong']['local']['hunyuan']['current_run']
        rid = actor_id(self.instance, row['boss_id'])
        if run is None or run['waves'][run['wave']] != [rid] or rid in context['dead']:
            raise ValueError('魂渊生成目标不属于当前波次')
        maximum = row['max_hp']
        hp = [maximum, maximum] if reset_health else context['hp'].get(str(rid), [maximum, maximum])
        attrs = row['original_definition']['attributes']
        md = int(attrs['nMAX_DINGLI'])
        wire = (row['position']['x'], row['position']['y'], ground['wire_z'], row['position']['layer'])
        physical = wire[:2] + (ground['physical_z'], wire[3])
        npc = NpcSpawn(rid, row['template_id'], *wire[:3], layer=wire[3],
                       name=row['name'], level=row['level'], instance_id=row['boss_id'],
                       hp=tuple(hp), camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
        node = dict(row=copy.deepcopy(row), actor=rid, hp=tuple(hp), dingli=(md, md),
                    wire=wire, physical=physical, spawn_wire=wire, spawn_physical=physical,
                    aggro=False, phase=0, next_attack=0, skill_ready={}, last_move=self.clock(),
                    step=None, skill_index=0, visible=True, owned_facing_radians=float(npc.direction),
                    owned_facing_verified=True, owned_facing_origin='local Hunyuan NpcSpawn direction')
        packets = [build_npc_leave(actor) for actor, old in self.dungeon_units.items() if old['visible']]
        packets.extend((build_npc_spawn(npc), build_unit_powers(rid, hp=hp, dingli=(md, md))))
        context['hp'][str(rid)] = list(hp)
        self._commit(proposed, resetting_encounter=True)
        self._cancel_followups('hunyuan_spawn')
        self.document_control.clear()
        self.document_control.actor = rid
        self.boss = node
        self.dungeon_units = {rid: node}
        self.emit('hunyuan_wave_spawned', instance=self.instance, wave=row['boss_id'], actor=rid)
        return packets

    def preflight(self, mid, inner):
        if self.active() and self.context['phase'] == 'complete':
            from skill_protocol import decode_cast_request
            from skill_support import build_cast_failure
            req = decode_cast_request(inner)
            return [build_cast_failure(req['spell_id'], req['request_flow'])]
        return super().preflight(mid, inner)

    def poll_replies(self):
        if not self.active():
            return []
        if self.context['phase'] == 'active' and self.store.state.powers[0][0] <= 0:
            proposed = copy.deepcopy(self.store.state)
            prepare_failure(proposed)
            self._commit(proposed)
        if self.context['phase'] == 'complete':
            return self.retire()
        return super().poll_replies()

    def retire(self):
        self._cancel_followups('hunyuan_ended')
        self._cancel_walk_query()
        self.document_control.clear()
        packets = []
        for actor, node in self.dungeon_units.items():
            if node['visible']:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        return packets

    def before_leave(self):
        if self.active() and self.context['phase'] != 'complete':
            proposed = copy.deepcopy(self.store.state)
            prepare_failure(proposed)
            self._commit(proposed)
        return self.retire()


class _Exit:
    """Travel既有exit_recovery接口：退出失败不提前清运行时或发送复起。"""
    def __init__(self, host, request_id, command, result):
        self.host = host
        self.request_id = request_id
        self.command = command
        self.result = result
        self.before = host.store.state
        self.dead = self.before.powers[0][0] <= 0
        if self.dead:
            from native_item_effects import build_power_sync
            self.old_sync = host.dungeon.effect.sync()
            self.powers = dict(host.dungeon.effect.powers)
            for index in (0, 1):
                maximum = self.before.powers[index][1]
                self.powers[index] = (maximum, maximum)
            self.new_sync = build_power_sync(host.c.role['actor_id'], self.powers)

    def prepare(self, proposed):
        if self.host.store.state is not self.before:
            raise ValueError('魂渊退出原Store已经变化')
        prepare_departure(proposed, proposed.travel['pending']['previous_instance'])
        proposed.gm_history[self.request_id] = dict(command=self.command, result=self.result)
        if self.dead:
            for index in (0, 1):
                proposed.powers[index] = self.powers[index]

    def scene_packets(self, packets):
        return [self.new_sync if self.dead and packet == self.old_sync else packet for packet in packets]

    def installed(self):
        runtime = self.host.dungeon
        packets = runtime.retire()
        packets.extend(runtime._clear_casts())
        return packets


class Hunyuan:
    def __init__(self, coordinator, terrain, emit, *, clock=time.monotonic, rng=None):
        self.c = coordinator
        self.emit = emit
        self.dungeon = HunyuanDungeon(coordinator, terrain, emit, clock=clock, rng=rng)

    @property
    def store(self):
        return self.c.active[2].store

    def _local(self, proposed):
        proposed.travel.setdefault('yulingong', initial_progress(int(self.store.wall_clock())))
        local = ensure_local(proposed.travel)
        local.setdefault('hunyuan', rules.initial())
        return local

    def query(self):
        with transaction_lock(self.store):
            proposed = copy.deepcopy(self.store.state)
            self._local(proposed)
            if proposed.travel != self.store.state.travel:
                self.store._commit(proposed)
            state = self.store.state
            panel = rules.panel_snapshot(state, now=int(self.store.wall_clock()))
            context = state.travel['instance']
            ready = self.c.scene_ready and state.travel['pending'] is None
            panel['challenge_enabled'] &= bool(ready and context is None
                and self.c.role['level'] >= 120 and state.powers[0][0] > 0)
            panel['quit_enabled'] = bool(ready and instance(context))
            panel['battle'] = (dict(instance_id=context['id'], phase=context['phase'],
                                    cleared_waves=len(context['dead']), **context['hunyuan'])
                               if instance(context) else None)
            return panel

    def _command(self, operation, request_id, **fields):
        validate_token(request_id, '魂渊GM请求编号')
        command = dict(action='yulingong_hunyuan', operation=operation, **fields)
        previous = self.store.state.gm_history.get(request_id)
        if previous is not None:
            if previous['command'] != command:
                raise ValueError('请求编号已用于其他操作')
            self.store.assert_current_save()
        elif len(self.store.state.gm_history) >= 4096:
            raise ValueError('GM 操作记录已满')
        return command, previous

    def _token(self, request_id):
        return hashlib.sha256(b'hunyuan-gm:' + request_id.encode()).hexdigest()

    def challenge(self, layer, drop_index, *, request_id):
        with transaction_lock(self.store):
            state = self.store.state
            command, previous = self._command('challenge', request_id, layer=layer, drop_index=drop_index)
            if previous is not None:
                return copy.deepcopy(previous['result']), []
            if not self.c.scene_ready or state.travel['pending'] is not None or state.travel['instance'] is not None:
                raise ValueError('请先完成切图或退出当前副本')
            if self.c.role['level'] < 120 or state.powers[0][0] <= 0:
                raise ValueError('魂渊需要120级且未重伤')
            now = int(self.store.wall_clock())
            instance_id = int.from_bytes(uuid.uuid4().bytes[:8], 'big')
            context = dict(id=instance_id, plane_id=MAP_ID, map_id=MAP_ID,
                           origin=self.c.travel.current_location(), location=dict(ENTRY),
                           created=now, phase='loading', session=self.c.session_nonce,
                           hp={}, dead=[], casts=[],
                           hunyuan=dict(layer=layer, drop_index=drop_index, result=None))
            waves = [[actor_id(instance_id, n)] for n in range(1, rules.WAVES + 1)]
            preview = copy.deepcopy(state)
            self._local(preview)
            rules.challenge(preview, layer, drop_index, now=now, instance_id=instance_id, waves=waves)
            cost = next(mode['stamina_cost'] for mode in rules.drop_options(layer, now=now)
                        if mode['drop_index'] == drop_index)
            result = dict(message='本地魂渊挑战已预约，请等待地图加载。', layer=layer,
                          drop_index=drop_index, instance_id=instance_id, local_rules=True)

            def prepare(proposed):
                self._local(proposed)
                rules.challenge(proposed, layer, drop_index, now=now, instance_id=instance_id, waves=waves)
                proposed.gm_history[request_id] = dict(command=command, result=result)

            packets = self.c.travel.change_instance(dict(ENTRY), context, self._token(request_id),
                prepare_entry=prepare, yulingong_stamina=cost)
            return result, packets

    def quit(self, *, request_id):
        with transaction_lock(self.store):
            command, previous = self._command('quit', request_id)
            if previous is not None:
                return copy.deepcopy(previous['result']), []
            context = self.store.state.travel['instance']
            if not instance(context) or self.store.state.travel['pending'] is not None:
                raise ValueError('当前不在可退出的魂渊实例')
            result = dict(message='已退出本地魂渊。', instance_id=context['id'], local_rules=True)
            packets = self.c.travel.change_instance(copy.deepcopy(context['origin']), None,
                self._token(request_id), exit_recovery=_Exit(self, request_id, command, result))
            return result, packets

    def claim(self, layer, *, request_id):
        with transaction_lock(self.store):
            command, previous = self._command('claim', request_id, layer=layer)
            if not self.c.scene_ready or self.store.state.travel['pending'] is not None:
                raise ValueError('请等待角色场景加载完成')
            proposed = copy.deepcopy(self.store.state)
            self._local(proposed)
            if previous is not None:
                result = copy.deepcopy(previous['result'])
            else:
                outcome = rules.claim_layer(proposed, layer, now=int(self.store.wall_clock()),
                                            used_guids=self.store.inventory_guids(proposed))
                result = dict(message='魂渊本层奖励已放入背包。', outcome=outcome, local_rules=True)
                proposed.gm_history[request_id] = dict(command=command, result=result)
                self.store._commit(proposed)
            mall = self.c.active[2]
            mall._restore()
            money = bytearray(mall.money())
            # Mall.money当前只覆盖27；保留全包其他货币/配额，补本玩法真实26币。
            struct.pack_into('>Q', money, 20 + 26 * 8,
                             self.store.state.wallets.get('native_money_26', 0))
            return result, [*mall.snapshot_packets(), bytes(money)]

    def handle_request(self, mid, inner):
        return None

    def scene_loaded(self, map_id):
        return self.dungeon.scene_loaded(map_id)

    def poll_replies(self):
        return self.dungeon.poll_replies()
