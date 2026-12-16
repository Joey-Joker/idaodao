"""绝智傀儡首层，同场参战、文档治疗与易伤窗口。"""
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
import copy
import json
import math
import uuid

from native_dungeon_damage import DamageRejected
from native_dungeon_hazard import HazardHit
from native_dungeon_packets import build_unit_powers
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave

MAPS = (11620, 11621)


@lru_cache(maxsize=1)
def resources():
    data = json.loads((Path(__file__).parent / 'static/dungeons/juezhi_puppets.json').read_bytes())
    if data['schema'] != 'offline-juezhi-puppets-v1':
        raise ValueError('绝智傀儡资料版本不符')
    return data


def damage_nodes():
    result = {}
    for skill, row in resources()['skills'].items():
        f = row['fields']
        result[skill] = dict(id=int(skill),
            fields={key: f[key] for key in ('m_eLifeDamageType', 'm_nLifeDamageValue',
                'm_fLifeDamageFactor', 'm_fLifeDamageParam', 'm_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'], distanceMax=f['m_nNeedsDistanceMax'],
                range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
            declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']),
            cost_mp=f['m_nCostMP'], behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
            fixed_categories=[f['m_nCategory'+str(i)] for i in range(1, 5)],
            source='saved complete SkillLogical row; LOCAL cadence', original_row_sha256=row['sha256'])
    return result


def unfinished(owner):
    mechanic = owner.document_mechanics
    return type(mechanic) is JuezhiPuppets and not mechanic.state['closed']


def reset_draft(owner, draft):
    from native_dungeon_runtime import actor_id
    context = draft.travel['instance']
    actors = {actor_id(owner.instance, bid) for bid in (1, 2, 4)}
    for actor in actors:
        context['hp'].pop(str(actor), None)
    context['dead'] = [a for a in context['dead'] if a not in actors]


class PuppetHit(HazardHit):
    @property
    def receipt(self):
        return f'juezhi-hit:{self.controller.token}:{self.serial}:{self.source_actor}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.hazard_serial != self.serial or self.source is None
                or self.source['hp'][0] <= 0 or m.expired()
                or self.actors != (self.source_actor,)):
            raise ValueError('绝智傀儡原来袭来源已变化')

    def committed(self):
        m = self.controller
        if self.receipt not in m.r.context['casts']:
            raise ValueError('绝智傀儡来袭缺少成功 Store')
        m.hazard_serial += 1
        m.next_damage = m.r.clock() + resources()['local']['basic_cadence_seconds']
        m.attack_cursor += 1


class JuezhiPuppets:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.token = uuid.uuid4().hex
        self.bound_scope = self.scope()
        self.spec = resources()['maps'][str(runtime.context['map_id'])]
        if self.boss['row']['template_id'] != self.spec['templates']['1']:
            raise ValueError('绝智傀儡 owner 必须使用本图原燕二模板')
        self.state = dict(joined=[1], down=[], deadline=None, next_heal=None, round=1, closed=False)
        self.serial = 0
        self.finished_serial = -1
        self.target_transition = None
        self.nodes = {}
        self.ground = {}
        self.query = None
        self.query_serial = 0
        self.retry_at = 0
        self.pending = None
        self.pending_phase = None
        self.hazard_serial = 0
        self.next_damage = runtime.clock() + resources()['local']['basic_cadence_seconds']
        self.attack_cursor = 0
        self.history = []
        self.closed = False
        from native_dungeon_juezhi_combo import Combo
        self.combo = Combo(self)

    def scope(self):
        return self.r.mall.actor, self.r.context['map_id'], self.r.scene, self.r.instance

    def active(self):
        return (not self.closed and not self.state['closed'] and self.r.document_mechanics is self
                and self.r.boss is self.boss and self.r.active()
                and self.r.store.state.powers[0][0] > 0)

    def targets(self):
        return {self.boss['actor']: self.boss, **self.nodes}

    def expired(self):
        deadline = self.state['deadline']
        return deadline is not None and self.r.clock() >= deadline

    def urgent(self):
        return (self.pending is not None or self.pending_phase is not None
                or self.combo.pending is not None or self.expired())

    def blocked(self):
        return self.urgent() or not self.ground or len(self.targets()) != len(self.state['joined'])

    def project(self, npc, *, state=None):
        if npc.actor_id not in self.targets():
            return npc
        state = self.state if state is None else state
        node = self.targets()[npc.actor_id]
        bid = node['row']['boss_id']
        marker = 'juezhi-vulnerability'
        multiplier = npc.hp_damage_multiplier
        if marker in npc.adapter_notes:
            multiplier /= resources()['local']['vulnerability_multiplier']
        notes = tuple(note for note in npc.adapter_notes if note != marker)
        vulnerable = state['deadline'] is not None and bid in (1, 2) and not state['closed']
        if vulnerable:
            multiplier *= resources()['local']['vulnerability_multiplier']
            notes += (marker,)
        return replace(npc, enemy=bool(self.ground) and bid not in state['down'] and not state['closed'],
                       visible=True, hp_damage_multiplier=multiplier, adapter_notes=notes)

    def spawn_packets(self, node):
        row, wire = node['row'], node['wire']
        attrs = row['original_definition']['attributes']
        return [build_npc_spawn(NpcSpawn(node['actor'], row['template_id'], *wire[:3], layer=wire[3],
                name=row['name'], level=row['level'], instance_id=row['boss_id'], hp=node['hp'],
                camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))),
                build_unit_powers(node['actor'], hp=node['hp'], dingli=node['dingli'])]

    def _node(self, bid):
        from native_dungeon_runtime import actor_id
        row = next(row for row in self.r.rows if row['boss_id'] == bid)
        if row['template_id'] != self.spec['templates'][str(bid)]:
            raise ValueError('绝智傀儡参战模板变化')
        attrs = row['original_definition']['attributes']
        compact = {key: copy.deepcopy(row[key]) for key in
                   ('boss_id', 'template_id', 'name', 'level', 'max_hp', 'position', 'skills')}
        compact['original_definition'] = dict(attributes=copy.deepcopy(attrs))
        compact['basic_attack_skill'] = row.get('basic_attack_skill')
        hp, dp = row['max_hp'], int(attrs['nMAX_DINGLI'])
        physical, wire = self.ground[bid]
        return dict(row=compact, actor=actor_id(self.r.instance, bid), hp=(hp, hp), dingli=(dp, dp),
            physical=physical, wire=wire, spawn_physical=physical, spawn_wire=wire, visible=True,
            enemy=True, aggro=True, phase=0, next_attack=0, skill_ready={}, last_move=self.r.clock(),
            step=None, skill_index=0, owned_facing_radians=0., owned_facing_verified=True,
            owned_facing_origin='original template and terrain query; LOCAL fixed facing')

    def _layout(self):
        now = self.r.clock()
        if self.query is None:
            if now < self.retry_at:
                return []
            points = []
            for bid in (2, 4):
                row = next(row for row in self.r.rows if row['boss_id'] == bid)
                pos = row['position']
                points.append(dict(key=f'{self.token}:{self.query_serial}:{bid}',
                                   x=pos['x'], y=pos['y'], layer=pos['layer']))
            self.query_serial += 1
            ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor,
                self.r.context['map_id'], points, self.boss['wire'][2])
            if ticket:
                self.query = dict(ticket=ticket, points=points, deadline=now + 9)
            else:
                self.retry_at = now + 1
            return []
        query = self.query
        answer = self.r.terrain.take(query['ticket'])
        if answer is None and now < query['deadline']:
            return []
        self.query = None
        if answer is None or answer.get('timeout') or answer['scene'] != self.r.scene:
            self.r.terrain.cancel_height(query['ticket'])
            self.retry_at = now + 1
            return []
        rows = {point['key']: point for point in answer['points']}
        ground = {}
        for bid, point in zip((2, 4), query['points']):
            result = rows.get(point['key'])
            if (result is None or not result.get('ok')
                    or any(result[key] != point[key] for key in ('x', 'y', 'layer'))
                    or not all(math.isfinite(result[key]) for key in ('wire_z', 'physical_z'))):
                self.retry_at = now + 1
                return []
            ground[bid] = ((point['x'], point['y'], result['physical_z'], point['layer']),
                           (point['x'], point['y'], round(result['wire_z']), point['layer']))
        self.ground = ground
        return []

    def validate_store(self, draft):
        if self.closed or self.state['closed']:
            return
        context = draft.travel.get('instance')
        # 原 Travel 退出保存成功后才清理本场预约。
        if context is None or context['id'] != self.r.instance:
            return
        self.combo.validate_store(draft)
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('juezhi_control_pending')
        if self.pending_phase is not None and draft is not self.pending_phase['draft']:
            raise DamageRejected('juezhi_phase_pending')
        decreased = any(context['hp'].get(str(a), node['hp'])[0] < node['hp'][0]
                        for a, node in self.targets().items())
        if decreased and self.expired():
            raise DamageRejected('juezhi_window_expired')

    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.pending_phase is not None:
            raise ValueError('绝智傀儡已有待提交阶段')
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('绝智傀儡原待提交阶段已变化')
        self.pending_phase = dict(entry=entry, packet=packet, phase=phase, draft=draft,
                                  before=self.r.store.state, finish=finish)
        return self.resume_phase(entry, packet)

    def _phase_current(self):
        from native_tianxiang_current_source import cancelled
        pending = self.pending_phase
        entry, packet, phase = pending['entry'], pending['packet'], pending['phase']
        # 已授权伤害保留原提交资格；保存延迟不重新计算接收时限。
        return (self.r.c.active[0].entry_skills is entry and entry.issued.get(packet) is phase
                and phase['valid'] and entry.generation == phase['generation']
                and not cancelled(entry, phase))

    def resume_phase(self, entry, packet):
        pending = self.pending_phase
        if (pending['entry'] is not entry or pending['packet'] != packet
                or not self._phase_current()
                or self.r.store.state is not pending['before']):
            raise ValueError('绝智傀儡原待提交阶段已变化')
        self.validate_store(pending['draft'])
        packets = pending['finish']()
        self.pending_phase = None
        return packets

    def _control(self, kind, *, nodes=None):
        from native_dungeon_juezhi_combat import Combat, validate, installed, finish_targets
        if self.pending is None:
            draft = copy.deepcopy(self.r.store.state)
            combat = Combat(self, draft)
            combat.control(draft, kind, nodes=nodes, now=self.r.clock())
            self.pending = dict(draft=draft, transition=combat.seal(draft), kind=kind)
        pending = self.pending
        validate(pending['transition'], pending['draft'])
        self.r._commit(pending['draft'])
        packets = installed(pending['transition']) + finish_targets(pending['transition'])
        self.pending = None
        return packets

    def poll(self):
        if not self.active():
            return []
        sample = self.r._sample()
        leash = max(3000, int(self.boss['row']['original_definition']['attributes'].get('nChaseRange', 8000)))
        if (sample is not None and self.boss['aggro']
                and math.dist(sample[0][:3], self.boss['spawn_physical'][:3]) > leash):
            return self.r._reset_leash(sample[0])
        if self.expired() and (self.pending is None or self.pending['kind'] != 'timeout'):
            self.combo.cancel('juezhi_window_expired')
            self.r.c.active[0].entry_skills.cancel('juezhi_window_expired')
            self.pending_phase = None
            self.pending = None
            self.r._cancel_followups('juezhi_window_expired')
            return self._control('timeout')
        if self.combo.pending is not None:
            return self.combo.retry()
        if self.pending is not None:
            return self._control(self.pending['kind'])
        if self.pending_phase is not None:
            from native_entry_runtime import accept
            pending = self.pending_phase
            if not self._phase_current():
                self.pending_phase = None
                return []
            return accept(self.r, self.pending_phase['packet'])
        if not self.ground:
            return self._layout()
        missing = [bid for bid in self.state['joined']
                   if bid != 1 and not any(n['row']['boss_id'] == bid for n in self.nodes.values())]
        if missing:
            nodes = [self._node(bid) for bid in missing]
            return self._control('spawn', nodes={n['actor']: n for n in nodes})
        now = self.r.clock()
        combo_packets = self.combo.poll()
        if combo_packets is not None:
            return combo_packets
        if self.state['next_heal'] is not None and now >= self.state['next_heal']:
            return self._control('heal')
        if self.boss['aggro'] and now >= self.next_damage:
            live = [n for n in self.targets().values() if n['row']['boss_id'] in (1, 2) and n['hp'][0] > 0]
            sample = self.r._sample()
            if live and sample is not None:
                node = live[self.attack_cursor % len(live)]
                skill = 235000 if node is self.boss else 235050
                hit = PuppetHit(self, self.hazard_serial, (node['actor'],), sample[0], 0,
                                skill_id=skill, source_actor=node['actor'], ordinary_skill=skill)
                return self.r._attack(sample[0], environment=hit)
        return []

    def holding(self):
        return True

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def cleanup(self, *, send_leave=True):
        if self.closed:
            return []
        if self.query is not None:
            self.r.terrain.cancel_height(self.query['ticket'])
        packets = []
        for actor, node in self.nodes.items():
            if self.r.dungeon_units.get(actor) is node:
                self.r.dungeon_units.pop(actor)
                if send_leave:
                    packets.append(build_npc_leave(actor))
        self.nodes.clear()
        self.combo.cancel('encounter_cleanup')
        self.query = self.pending = self.pending_phase = None
        self.closed = True
        return packets

    def snapshot(self):
        return dict(kind='juezhi_puppets', token=self.token, **copy.deepcopy(self.state),
                    original_f_verified=False, operations=self.combo.operations(), targets=[],
                    combo=self.combo.snapshot(),
                    text='燕二80%唐一百参战，60%越九九参战；先击败治疗者，再于300秒内收尾。',
                    entities=[dict(actor=a, name=n['row']['name'], hp=list(n['hp']),
                                   position=n['physical']) for a, n in self.targets().items()])
