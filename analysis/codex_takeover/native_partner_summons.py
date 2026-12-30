"""伙伴出战实体的离线生命周期；跟随采用已验证的玩家坐标同步。"""
import hashlib
import json
import math
import time
from functools import cache
from pathlib import Path

import native_partner_catalog as catalog
import native_partner_growth as growth
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave, build_npc_position_sync

PARTNER_REACH = 600
PARTNER_RECOVERY_SECONDS = 30


@cache
def _attack_profiles():
    root = Path(__file__).parent / 'static/companions'
    ai = json.loads((root / 'companion_combat_sources_20261123.json').read_bytes())
    skills = json.loads((root / 'partner_ai_skill_resources_20261124.json').read_bytes())['skills']
    result = {}
    for npc_id, npc in ai['partner_npcs'].items():
        candidates = []
        damaging_candidates = []
        composite_candidates = []
        for action in ai['partner_ai'][str(npc['ai'])]['actions']:
            target = action['target']
            if (action['action_type'] != 1 or action['delay_ms'] != 0
                    or target != {'iType': '2', 'iFilterTemplateId': '3'}):
                continue
            for skill_id in action['params']:
                row = skills.get(str(skill_id))
                if row is None:
                    continue
                fields = row['fields']
                behavior = int(fields.get('m_nBehaviorID') or 0)
                minimum = int(fields.get('m_nNeedsDistanceMin') or 0)
                reach = int(fields.get('m_nNeedsDistanceMax') or 0)
                cooldown = float(fields.get('m_fCDLength') or 0)
                subskills = fields['m_kSubSkillsArray']
                has_damaging_subskill = any(
                    int(skills[str(subskill)]['fields']['m_nBehaviorID'] or 0) > 0
                    and float(skills[str(subskill)]['fields']['m_fLifeDamageFactor'] or 0) > 0
                    and float(skills[str(subskill)]['fields']['m_fLifeDamageParam'] or 0) > 0
                    for subskill in subskills)
                if 0 < reach <= 10000 and 0 <= minimum <= reach and 0 <= cooldown <= 60000:
                    if behavior > 0 and not subskills:
                        candidate = (action['group_priority'], skill_id, minimum, reach, cooldown)
                        candidates.append(candidate)
                        if (float(fields['m_fLifeDamageFactor'] or 0) > 0
                                and float(fields['m_fLifeDamageParam'] or 0) > 0):
                            damaging_candidates.append(candidate)
                    elif behavior == 0 and has_damaging_subskill:
                        composite_candidates.append((action['group_priority'], skill_id, minimum, reach, cooldown))
        candidate_groups = (damaging_candidates, candidates, composite_candidates)
        if any(candidate_groups):
            result[npc_id] = tuple(
                tuple(sorted(group, key=lambda row: row[:2], reverse=True))
                for group in candidate_groups
            )
    return result


def _spawn_packet(entity, position):
    progression = entity['revision']
    partners = catalog.advanced_partners() if progression[1] else catalog.partners()
    base = partners[entity['partner']]
    return build_npc_spawn(NpcSpawn(entity['actor'], entity['npc_id'], *position[:3], layer=position[3],
        name=base['name'], level=progression[0], hp=entity['hp'], camp=10, nature=5,
        lord_rid=entity['scope'][1]))


class Packet(bytes):
    def __new__(cls, raw, kind, entity, position=None):
        packet = super().__new__(cls, raw)
        packet.kind, packet.entity, packet.position = kind, entity, position
        return packet


class PartnerSummons:
    def __init__(self, coordinator, terrain, emit, clock=time.monotonic):
        self.c, self.terrain, self.emit, self.clock = coordinator, terrain, emit, clock
        self.entity = None
        self.serial = 0
        self.next_follow = 0
        self.recovery_until = {}
        self.binding = None
        self.pending = []
        self.failed_connection = None

    def reset(self):
        if self.binding is not None:
            self.binding[1].npc_rids.clear()
        if self.c.partners is not None:
            self.c.partners.npc_rids.clear()
        self.entity, self.binding = None, None
        self.pending.clear()
        self.next_follow = 0
        return []

    def _bind(self):
        c = self.c
        binding = None
        if (c.connection is not None and c.connection is not self.failed_connection
                and c.partners is not None and c.role is not None and c.npcs is not None):
            binding = (c.connection, c.partners, c.session_nonce, c.role['actor_id'],
                       c.npcs.map_id, c.npcs.scene, c.instance_id)
        if binding != self.binding:
            self.reset()
            self.binding = binding
        if self.binding is None:
            return False
        try:
            c.active[2].store.assert_current_save()
        except (OSError, ValueError):
            return False
        return True

    def _wanted(self):
        c = self.c
        if (self.binding is None or not c.scene_ready
                or self.clock() < self.recovery_until.get(self.binding[3], 0)):
            return None
        state = c.active[2].store.state
        pid = state.partners['infight']
        if not pid or state.powers[0][0] <= 0 or state.travel.get('pending') is not None:
            return None
        progression = state.partners['owned'][str(pid)]
        record = growth.project_record(pid, progression, state.partners['equipment'])
        hp = max(1, int(next(value for kind, value, _ in record['second_attrs'] if kind == 0)))
        return pid, (progression['level'], progression['advanced'], hp, c.partners.deployment_version)

    def combat_entity(self):
        if not self._bind():
            self.clear()
            return None
        if self.entity is not None and self.entity['sent'] and self.entity['hp'][0] > 0:
            return self.entity
        return None

    def combat_stats(self, entity, mob, maximum_range=PARTNER_REACH):
        """Read stats for the current deployment at its last sent position."""
        if self.combat_entity() is not entity:
            return None
        position = entity['position']
        target = mob['wire_position']
        if position[3] != target[3] or math.dist(position[:3], target[:3]) > maximum_range:
            return None
        state = self.c.active[2].store.state
        pid = entity['partner']
        if (not self.c.scene_ready or state.partners['infight'] != pid
                or state.powers[0][0] <= 0 or state.travel['pending'] is not None):
            return None
        progression = state.partners['owned'][str(pid)]
        record = growth.project_record(pid, progression, state.partners['equipment'])
        names = growth.secondary_ids()
        values = {kind: value for kind, value, _ in record['second_attrs']}
        stats = {name: values[index] for name, index in names.items() if index in values}
        if entity['revision'] != (progression['level'], progression['advanced'],
                                  max(1, int(stats['max_hp'])), self.c.partners.deployment_version):
            return None
        return stats

    @staticmethod
    def attack_profile(entity, distance=None, *, now=None):
        """无距离时查询伤害候选；实际攻击按距离和单调时钟检查冷却。"""
        from native_partner_combat_ai import select_attack
        return select_attack(entity, distance, time.monotonic() if now is None else now)

    @staticmethod
    def attack_damage(entity, mob, stats):
        from partner_equipment_effects import apply_damage_enhance
        attrs = mob['original_definition']['attributes']
        external = (stats['waigong_atk_min'] + stats['waigong_atk_max']) / 2
        internal = (stats['neigong_atk_min'] + stats['neigong_atk_max']) / 2
        defense_scale = 200 + 40 * entity['revision'][0]
        external_defense = max(0, float(attrs.get('nWAIGONG_DEF', 0)))
        internal_defense = max(0, float(attrs.get('nNEIGONG_DEF', 0)))
        damage = 0.15 * (external / (1 + external_defense / defense_scale)
                         + internal / (1 + internal_defense / defense_scale))
        damage = apply_damage_enhance(damage, stats, int(attrs['nLevel']))
        return min(max(0, mob['hp'][0] - mob.get('hp_floor', 0)), max(0, int(damage)))

    def receive_hit(self, entity, hp):
        entity['hp'] = hp
        if hp[0] == 0:
            self.recovery_until[entity['scope'][1]] = self.clock() + PARTNER_RECOVERY_SECONDS
            self.clear()

    def clear(self):
        current = self._bind()
        entity, self.entity = self.entity, None
        # 保留同一场景尚未发送的退场，取消未送达的召唤、移动和旧列表。
        self.pending[:] = [p for p in self.pending
                           if p.kind == 'leave' or current and p.kind == 'list' and p.entity is None]
        if self.c.partners is not None:
            self.c.partners.npc_rids.clear()
        if entity is not None and entity['sent']:
            self.pending.append(Packet(build_npc_leave(entity['actor']), 'leave', entity))
        return list(self.pending)

    def poll(self):
        if not self._bind():
            return self.clear()
        wanted = self._wanted()
        if wanted is None:
            if self.entity is None and not self.pending:
                self.c.partners.npc_rids.clear()
                return []
            return self.clear()
        pid, revision = wanted
        if self.entity and (self.entity['partner'], self.entity['revision']) != wanted:
            self.clear()
        scope = self.binding[2:]
        sample = self.terrain.player_sample(scope[3], scope[1], scope[2]) if self.terrain else None
        if sample is None:
            return list(self.pending)
        position = tuple(sample['position'])
        if self.entity is None:
            self.serial += 1
            actor = (2 << 48) | int.from_bytes(hashlib.sha256(repr((scope, pid, self.serial)).encode()).digest()[:6], 'big')
            level, advanced, hp, _ = revision
            base = (catalog.advanced_partners() if advanced else catalog.partners())[pid]
            self.entity = dict(actor=actor, partner=pid, npc_id=int(base['npc_id']), scope=scope, position=position,
                               revision=revision, hp=(hp, hp), sent=False)
            self.pending.append(Packet(_spawn_packet(self.entity, position), 'spawn', self.entity, position))
        elif not self.entity['sent'] and self.pending and self.pending[0].kind == 'spawn':
            raw = _spawn_packet(self.entity, position)
            if self.pending[0] != raw:
                self.pending[0] = Packet(raw, 'spawn', self.entity, position)
        elif self.entity['sent']:
            previous = self.entity['position']
            needs_move = position[3] != previous[3] or math.dist(position[:3], previous[:3]) > 300
            if self.pending and self.pending[0].kind == 'move':
                if not needs_move:
                    self.pending.pop(0)
                else:
                    raw = build_npc_position_sync(self.entity['actor'], *position)
                    if self.pending[0] != raw:
                        self.pending[0] = Packet(raw, 'move', self.entity, position)
            elif not self.pending and self.clock() >= self.next_follow and needs_move:
                self.pending.append(Packet(build_npc_position_sync(self.entity['actor'], *position),
                                           'move', self.entity, position))
        return list(self.pending)

    def send(self, connection, packet):
        if type(packet) is not Packet:
            return False
        current = self._bind()
        if (self.binding is None or connection is not self.binding[0]
                or not self.pending or self.pending[0] is not packet):
            return True
        if not current and packet.kind != 'leave':
            self.clear()
            return True
        entity = packet.entity
        if packet.kind in ('spawn', 'move', 'list') and entity is not None:
            if (self.entity is not entity
                    or self._wanted() != (entity['partner'], entity['revision'])):
                self.clear()
                return True
            scope = entity['scope']
            if self.terrain is None or self.terrain.player_sample(scope[3], scope[1], scope[2]) is None:
                return True
            self.poll()
            if not self.pending or self.pending[0] is not packet:
                return True
        # 列表在实际发送时投影，包含已经送达的RID和等待期间发生的养成修改。
        raw = self.c.partners.initial() if packet.kind == 'list' else packet
        if raw is None:
            return True
        from native_local_server import wire
        binding = self.binding
        try:
            connection.sendall(wire(raw))
        except OSError:
            # sendall失败可能已写出部分字节；沿用服务端断线处理，不在坏流上重放。
            with binding[1].lock:
                self._bind()
                if self.binding == binding:
                    self.failed_connection = connection
                    self.reset()
            raise
        with binding[1].lock:
            current = self._bind()
            if self.binding != binding:
                return True
            if self.pending and self.pending[0] is packet:
                self.pending.pop(0)
            if packet.kind in ('spawn', 'move'):
                entity['position'] = packet.position
                if packet.kind == 'spawn':
                    entity['sent'] = True
                if self.entity is not entity:
                    if not any(p.kind == 'leave' and p.entity is entity for p in self.pending):
                        self.pending.insert(0, Packet(build_npc_leave(entity['actor']), 'leave', entity))
                    return True
                # 写入期间可能已撤下或重选；已发实体仍需退场，不能恢复旧RID。
                if self._wanted() != (entity['partner'], entity['revision']):
                    self.clear()
                    return True
            if not current:
                self.clear()
                return True
            if packet.kind == 'spawn':
                if (self.pending and self.pending[0].kind == 'spawn'
                        and self.pending[0].entity is entity):
                    self.pending.pop(0)
                self.c.partners.npc_rids[entity['partner']] = entity['actor']
                self.next_follow = self.clock() + 0.5
                self.emit('partner_summoned', actor=entity['actor'], owner=entity['scope'][1],
                          partner_id=entity['partner'])
            elif packet.kind == 'move':
                self.next_follow = self.clock() + 0.5
            if packet.kind in ('spawn', 'leave') and not self.pending:
                initial = self.c.partners.initial()
                if initial is not None:
                    self.pending.append(Packet(initial, 'list', self.entity))
        return True
