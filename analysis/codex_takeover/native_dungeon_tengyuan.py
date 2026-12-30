"""藤原安圣普通与挑战 P1：冲锋分身顺时针两轮矩形斩击。"""
from dataclasses import dataclass
from functools import lru_cache
import copy
import math
from pathlib import Path
import re
from uuid import uuid4

from native_dungeon_hazard import HazardHit
from native_dungeon_packets import build_npc_move, build_unit_powers
from native_dungeon_runtime import actor_id
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe
from native_dungeon_cast_visuals import CastVisuals

BOSSES = {11617: 20251230, 11618: 20251201}
CLONES = (20251202, 20251203, 20251204, 20251205)
NINPO_CLONES = (20251215, 20251216, 20251217, 20251218)
SKILLS = ((233531, 233535), (233532, 233536),
          (233533, 233537), (233534, 233538))
# 路径尺寸、预警、间隔、触发频率及技能原伤害系数未在两份资料中量化。
HALF_WIDTH, HALF_HEIGHT = 1350, 900
STRIKE_WIDTH, HEIGHT = 260, 280
FIRST_WAVE, CAST_TIME, STRIKE_GAP, WAVE_GAP = 12., 1.5, .65, 32.
MOVE_SPEED = 6000
POINT_TIMEOUT = 4.
HESITATION_DURATION = 15.
HESITATION_DAMAGE_PER_MARK = .10
NINPO_DURATION = 90.
NINPO_FAKE_DAMAGE = 60000
PUPPET_INTERVAL = 20.
PUPPET_WARNING = 5.


def _source_file(template):
    resources = Path(__file__).resolve().parent / 'static/dungeons/all_sources'
    matches = list(resources.glob(f'all_npc_{template}_*.fragment.xml'))
    if len(matches) != 1:
        raise ValueError(f'藤原安圣分身模板 {template} 的原始 NPC 资源不唯一')
    return matches[0]


def resource_files():
    return tuple(_source_file(template) for template in CLONES)


@lru_cache(maxsize=4)
def _attributes(template):
    source = _source_file(template).read_text(encoding='utf8')
    opening = re.match(r'<mNpcProperty(?:[^>"]|"[^"]*")*>', source)
    if opening is None:
        raise ValueError(f'藤原安圣分身模板 {template} 的原始 NPC 定义缺失')
    attrs = dict(re.findall(r'(\w+)="([^"]*)"', opening.group()))
    if int(attrs['dwNpcID']) != template:
        raise ValueError('藤原安圣冲锋分身模板与原资源不符')
    return attrs


class DashHit(HazardHit):
    kind = 'tengyuan_dash'

    @property
    def source(self):
        return self.controller.clone

    @property
    def receipt(self):
        m = self.controller
        return f'tengyuan:{m.r.instance}:{m.token}:{self.serial}:{self.source_actor}:{self.skill_id}'

    def validate(self):
        m = self.controller
        if (m.r.document_mechanics is not m or not m.active()
                or m.serial != self.serial or m.clone['actor'] != self.source_actor
                or self.actors != (self.source_actor,)
                or not m.contacts(self.position)):
            raise ValueError('藤原安圣冲锋分身的场次或路径已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        plan = super().quote(defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        plan['notes'] = [*plan['notes'],
            '伤害使用分身原AI技能系数与原始NPC攻防；矩形路线上限、命中宽度和命中时点为离线补值。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('藤原安圣冲锋伤害尚未提交')
        self.controller.serial += 1


@dataclass(frozen=True)
class HesitationHit(HazardHit):
    kind = 'tengyuan_hesitation'
    expired: tuple = ()

    @property
    def receipt(self):
        m = self.controller
        return f'tengyuan-hesitation:{m.r.instance}:{m.token}:{self.serial}:{",".join(map(str, self.expired))}'

    def validate(self):
        m = self.controller
        now = m.r.clock()
        expired = tuple(i for i, deadline in enumerate(m.hesitation_deadlines)
                        if deadline <= now)
        if (m.r.document_mechanics is not m or not m.active() or m.stopped
                or not m.in_first_phase() or m.hesitation_serial != self.serial
                or expired != self.expired or not expired
                or m.boss['actor'] != self.source_actor
                or self.actors != (self.source_actor,)):
            raise ValueError('藤原安圣迟疑法场次或倒计时已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        plan = super().quote(defender, incoming=incoming,
                             incoming_modifiers=incoming_modifiers)
        plan['notes'] = [*plan['notes'],
            '漏传的迟疑法标记触发全屏惩罚；每个漏传标记造成最大气血10%的离线补值。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('藤原安圣迟疑法惩罚尚未提交')
        m = self.controller
        now = m.r.clock()
        for index in self.expired:
            m.hesitation_deadlines[index] = now + HESITATION_DURATION
        m.hesitation_serial += 1
        m.hesitation_round += 1
        m.r.emit('dungeon_tengyuan_hesitation_missed', instance=m.r.instance,
                 marks=[index + 1 for index in self.expired], damage=self.damage)


class FalseCloneHit(HazardHit):
    kind = 'tengyuan_false_clone'

    @property
    def source(self):
        return self.controller.ninpo_clones[self.source_actor]

    @property
    def receipt(self):
        m = self.controller
        return f'tengyuan-false-clone:{m.r.instance}:{m.token}:{self.serial}:{self.source_actor}'

    def validate(self):
        m = self.controller
        if (m.r.document_mechanics is not m or not m.active() or m.phase != 2
                or m.serial != self.serial or m.pending_explosion != self.source_actor
                or self.source_actor == m.ninpo_true_actor
                or self.actors != (self.source_actor,)):
            raise ValueError('藤原安圣假分身爆炸场次或目标已变化')

    def contacts(self, position):
        return self.actors

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        plan = super().quote(defender, incoming=incoming,
                             incoming_modifiers=incoming_modifiers)
        plan['notes'] = [*plan['notes'],
                         '破定假分身造成60000点伤害，按机制资料原值结算。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('藤原安圣假分身爆炸尚未提交')
        m = self.controller
        m.pending_explosion = None
        m.serial += 1
        m.r.emit('dungeon_tengyuan_false_clone_exploded',
                 instance=m.r.instance, actor=self.source_actor, damage=self.damage)


class PaperDollHit(HazardHit):
    kind = 'tengyuan_paper_doll'

    @property
    def source(self):
        return self.controller.boss

    @property
    def receipt(self):
        m = self.controller
        return f'tengyuan-paper-doll:{m.r.instance}:{m.token}:{self.serial}'

    def validate(self):
        m = self.controller
        mark = m.paper_doll_mark
        if (m.r.document_mechanics is not m or not m.active() or m.phase not in (2, 3)
                or m.serial != self.serial or mark is None or mark['protected']
                or mark['due'] > m.r.clock() or mark['target'] != m.r.mall.actor
                or self.actors != (m.boss['actor'],)):
            raise ValueError('藤原安圣纸人刺杀场次或点名目标已变化')

    def contacts(self, position):
        return self.actors

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        plan = super().quote(defender, incoming=incoming,
                             incoming_modifiers=incoming_modifiers)
        plan['notes'] = [*plan['notes'],
                         '必死之念由纸人拦截；本次没有纸人护身，按原文结算秒杀。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('藤原安圣纸人刺杀尚未提交')
        self.controller._finish_paper_doll(protected=False)


class Tengyuan:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.map_id = runtime.context['map_id']
        if self.boss['row']['template_id'] != BOSSES[self.map_id]:
            raise ValueError('藤原安圣首领模板与原地图资源不符')
        self.token = uuid4().hex
        self.cast_visuals = CastVisuals()
        self.serial = 0
        self.started = None
        self.next_action = None
        self.next_wave = None
        self.round = 0
        self.slot = 0
        self.pending = None
        self.corners = None
        self.cast = None
        self.clone = None
        self.visible_actor = None
        self.stopped = False
        self.hesitation_deadlines = []
        self.hesitation_serial = 0
        self.hesitation_started = False
        self.hesitation_commands = []
        self.hesitation_transfers = 0
        self.hesitation_round = 0
        self.shield_started = False
        self.shield_bombs_required = 3 if self.map_id == 11617 else 6
        self.shield_bombs = 0
        self.shield_until = None
        self.phase = 1
        self.ninpo_deadline = None
        self.ninpo_true_actor = None
        self.ninpo_true_slot = None
        self.ninpo_clones = {}
        self.ninpo_broken = set()
        self.ninpo_spawned = False
        self.ninpo_solved = False
        self.ninpo_failed = False
        self.pending_explosion = None
        self.paper_doll_mark = None
        self.paper_doll_count = 0
        self.paper_doll_required = 0
        self.paper_doll_phase = None
        self.next_paper_doll = None

    def state(self):
        if self.stopped or not self.active():
            return None
        if self.phase == 2:
            operations = []
            if self.ninpo_solved:
                ninpo_text = '真身已破定，忍法·异色结束。'
            elif self.ninpo_failed:
                ninpo_text = '90秒内未能识别真身，忍法·异色失败。'
            else:
                remaining = max(0., self.ninpo_deadline - self.r.clock())
                ninpo_text = (f'四个分身中3假1真，剩余{remaining:.1f}秒。攻击分身破定以确认身份。'
                              '本地资源没有分身颜色字段，分身颜色采用离线名称标识。')
            text = f'{ninpo_text} {self._paper_doll_state(operations)}'
            return dict(title='忍法·异色', token=self.token, round=self.hesitation_round,
                        text=text, operations=operations)
        if self.phase == 3:
            operations = []
            return dict(title='必死之念', token=self.token, round=self.hesitation_round,
                        text=self._paper_doll_state(operations), operations=operations)
        if self.phase != 1 or not self.hesitation_started or not self.in_first_phase():
            return None
        now = self.r.clock()
        marks = len(self.hesitation_deadlines)
        shield_bombs = (0 if self.shield_until is not None and self.shield_until <= now
                        else self.shield_bombs)
        if self.shield_until is not None and self.shield_until > now:
            shield_text = f'护盾已破，虚弱剩余{self.shield_until - now:.1f}秒。'
            shield_operations = []
        else:
            shield_text = f'无敌护盾：投掷炸弹{shield_bombs}/{self.shield_bombs_required}。'
            shield_operations = [dict(id='bomb', label='投掷炸弹', enabled=True)]
        return dict(title='迟疑法', token=self.token, round=self.hesitation_round,
                    text=f'{marks}个标记各有15秒倒计时。点击对应标记完成离线传递并重置该标记。'
                         f'已传递{self.hesitation_transfers}次。漏传会触发全屏伤害。{shield_text}',
                    operations=[*shield_operations, *(dict(id=f'pass:{index}',
                                     label=f'传递标记{index + 1} · '
                                           f'{max(0, self.hesitation_deadlines[index] - now):.1f}秒',
                                     enabled=self.hesitation_deadlines[index] > now)
                                for index in range(marks))])

    def interact(self, operation, token, round_id, command_id):
        if (not self.active() or token != self.token or type(round_id) is not int
                or round_id != self.hesitation_round
                or type(command_id) is not str or not command_id or command_id in self.hesitation_commands):
            raise ValueError('藤原安圣话本机制指令已过期')
        if operation == 'protect' and self.paper_doll_mark is not None:
            mark = self.paper_doll_mark
            if mark['protected'] or self.r.clock() >= mark['due']:
                raise ValueError('本次纸人护身时机已过')
            mark['protected'] = True
            self.hesitation_round += 1
            self.hesitation_commands = (self.hesitation_commands + [command_id])[-256:]
            self.r.emit('dungeon_tengyuan_paper_doll_attached',
                        instance=self.r.instance, target=mark['target'],
                        count=self.paper_doll_count + 1)
            return self.r._notice('纸人已贴身护住点名目标。')
        if self.phase != 1 or not self.in_first_phase() or not self.hesitation_started:
            raise ValueError('藤原安圣迟疑法当前不可交互')
        if (operation == 'bomb' and self.shield_started
                and (self.shield_until is None or self.shield_until <= self.r.clock())):
            if self.shield_until is not None:
                self.shield_until = None
                self.shield_bombs = 0
            self.shield_bombs += 1
            self.hesitation_round += 1
            self.hesitation_commands = (self.hesitation_commands + [command_id])[-256:]
            if self.shield_bombs == self.shield_bombs_required:
                self.shield_until = self.r.clock() + 12.
                self.r.emit('dungeon_tengyuan_shield_broken', instance=self.r.instance,
                            bombs=self.shield_bombs)
                return self.r._notice('藤原安圣护盾已破，进入12秒虚弱。')
            self.r.emit('dungeon_tengyuan_bomb_thrown', instance=self.r.instance,
                        bombs=self.shield_bombs, required=self.shield_bombs_required)
            return self.r._notice(f'炸弹命中护盾（{self.shield_bombs}/{self.shield_bombs_required}）。')
        if type(operation) is not str or not operation.startswith('pass:'):
            raise ValueError('迟疑法只接受传递标记')
        index = next((i for i in range(len(self.hesitation_deadlines))
                      if operation == f'pass:{i}'), None)
        if index is None or self.hesitation_deadlines[index] <= self.r.clock():
            raise ValueError('该迟疑法标记已超时或编号无效')
        self.hesitation_deadlines[index] = self.r.clock() + HESITATION_DURATION
        self.hesitation_serial += 1
        self.hesitation_round += 1
        self.hesitation_transfers += 1
        self.hesitation_commands = (self.hesitation_commands + [command_id])[-256:]
        self.r.emit('dungeon_tengyuan_hesitation_transferred', instance=self.r.instance,
                    mark=index + 1, transfers=self.hesitation_transfers)
        return self.r._notice(f'迟疑法标记{index + 1}已传递，倒计时重置为15秒。')

    def shielded(self):
        if self.stopped or self.phase != 1 or not self.active() or not self.in_first_phase():
            return False
        return (self.shield_started and self.shield_until is None
                or self.shield_until is not None and self.r.clock() >= self.shield_until)

    def absorb_hit(self, receipt):
        if not self.active() or not self.shielded():
            raise ValueError('藤原安圣护盾当前没有吸收攻击')
        proposed = copy.deepcopy(self.r.store.state)
        context = proposed.travel['instance']
        if context['hp'].get(str(self.boss['actor'])) != list(self.boss['hp']):
            raise ValueError('藤原安圣护盾首领血量已变化')
        context['casts'] = (context['casts'] + [receipt])[-256:]
        self.r._commit(proposed)
        self.r.emit('dungeon_tengyuan_shield_absorbed', instance=self.r.instance,
                    receipt=receipt)
        return self.r._notice('攻击被藤原安圣护盾抵挡。')

    def _poll_hesitation(self, now):
        if not self.hesitation_started:
            self.hesitation_started = True
            count = 3 if self.map_id == 11617 else 6
            self.hesitation_deadlines = [now + HESITATION_DURATION] * count
            return self.r._notice(f'藤原安圣：迟疑法开始，场上出现{count}个标记。请在话本导航面板逐个传递，单个倒计时15秒。')
        expired = tuple(i for i, deadline in enumerate(self.hesitation_deadlines)
                        if deadline <= now)
        if not expired:
            return []
        sample = self.r._sample()
        if sample is None:
            return []
        damage = self.r.store.state.powers[0][1] * HESITATION_DAMAGE_PER_MARK * len(expired)
        hit = HesitationHit(self, self.hesitation_serial,
                            (self.boss['actor'],), sample[0], round(damage),
                            skill_id=66613, source_actor=self.boss['actor'], expired=expired)
        return self.r._attack(sample[0], environment=hit)

    def _poll_shield(self, now):
        if not self.shield_started:
            self.shield_started = True
            return self.r._notice(
                f'藤原安圣进入无敌护盾。投掷{self.shield_bombs_required}枚炸弹可破盾，并获得12秒虚弱窗口。')
        if self.shield_until is not None and now >= self.shield_until:
            self.shield_until = None
            self.shield_bombs = 0
            self.hesitation_round += 1
            return self.r._notice('12秒虚弱结束，藤原安圣重新获得护盾。')
        return []

    def active(self):
        r = self.r
        return (r.active() and r.document_mechanics is self and r.boss is self.boss
                and self.boss['hp'][0] > 0 and r.store.state.powers[0][0] > 0)

    def in_first_phase(self):
        return self.boss['hp'][0] * 100 > self.boss['hp'][1] * 70

    def _start_paper_doll_phase(self, phase, now):
        self.paper_doll_phase = phase
        self.paper_doll_count = 0
        self.paper_doll_required = (3 if phase == 2 else
                                    1 if self.map_id == 11617 else 2)
        self.paper_doll_mark = None
        self.next_paper_doll = now + PUPPET_INTERVAL

    def _paper_doll_state(self, operations):
        count = self.paper_doll_count
        required = self.paper_doll_required
        if self.paper_doll_mark is not None:
            mark = self.paper_doll_mark
            remaining = max(0., mark['due'] - self.r.clock())
            if mark['protected']:
                return f'必死之念 {count}/{required}。纸人已贴身护身，刺杀倒计时{remaining:.1f}秒。'
            operations.append(dict(id='protect', label='纸人护身', enabled=remaining > 0))
            return (f'必死之念 {count}/{required}。当前角色被点名，'
                    f'{remaining:.1f}秒内点击纸人护身，错过将被刺杀秒杀。')
        if count == required:
            return f'必死之念 {count}/{required}，本阶段点名次数已完成。'
        remaining = max(0., self.next_paper_doll - self.r.clock())
        return (f'必死之念 {count}/{required}，下次点名约{remaining:.1f}秒。'
                '本地单角色以纸人护身按钮表示纸人贴身拦截。')

    def _finish_paper_doll(self, *, protected):
        mark = self.paper_doll_mark
        if mark is None or mark['phase'] != self.phase:
            raise ValueError('藤原安圣纸人点名阶段已变化')
        self.paper_doll_mark = None
        self.paper_doll_count += 1
        self.hesitation_round += 1
        self.next_paper_doll = (self.r.clock() + PUPPET_INTERVAL
                                if self.paper_doll_count < self.paper_doll_required else None)
        event = ('dungeon_tengyuan_paper_doll_intercepted' if protected
                 else 'dungeon_tengyuan_paper_doll_failed')
        self.r.emit(event, instance=self.r.instance, target=mark['target'],
                    phase=self.phase, count=self.paper_doll_count,
                    required=self.paper_doll_required)

    def _poll_paper_doll(self, now):
        mark = self.paper_doll_mark
        if mark is None:
            if self.paper_doll_count >= self.paper_doll_required or now < self.next_paper_doll:
                return []
            self.paper_doll_mark = dict(target=self.r.mall.actor, phase=self.phase,
                                        due=now + PUPPET_WARNING, protected=False)
            self.hesitation_round += 1
            self.r.emit('dungeon_tengyuan_paper_doll_marked',
                        instance=self.r.instance, target=self.r.mall.actor,
                        phase=self.phase, count=self.paper_doll_count + 1,
                        required=self.paper_doll_required)
            visual = self.cast_visuals.begin(self.r,'paper',233401,self.boss['actor'],routine=0x21)
            return [visual, *self.r._notice(
                f'藤原安圣：必死之念点名当前角色，{PUPPET_WARNING:g}秒内使用纸人护身。')]
        if now < mark['due']:
            return []
        if mark['protected']:
            self._finish_paper_doll(protected=True)
            return self.cast_visuals.end('paper',0x400)+self.r._notice('纸人挡下藤原安圣的必死一击。')
        sample = self.r._sample()
        if sample is None:
            return []
        damage = self.r.store.state.powers[0][1]
        hit = PaperDollHit(self, self.serial, (self.boss['actor'],), sample[0],
                           damage, skill_id=233401,
                           source_actor=self.boss['actor'])
        packets=self.r._attack(sample[0], environment=hit)
        if self.paper_doll_mark is None:packets.extend(self.cast_visuals.end('paper',0x400))
        return packets

    def _remove_ninpo_clones(self):
        retired = [actor for actor in self.ninpo_clones
                   if self.r.context is not None and str(actor) in self.r.context['hp']]
        if retired:
            proposed = copy.deepcopy(self.r.store.state)
            context = proposed.travel['instance']
            for actor in retired:
                context['hp'].pop(str(actor), None)
            context['dead'] = [defeated for defeated in context['dead']
                               if defeated not in self.ninpo_clones]
            self.r._commit(proposed)
        packets = []
        for actor, clone in self.ninpo_clones.items():
            if clone['visible']:
                packets.append(build_npc_leave(actor))
                clone['visible'] = False
            self.r.dungeon_units.pop(actor, None)
        self.ninpo_spawned = False
        return packets

    def _retire_ninpo_clone(self, actor, clone):
        proposed = copy.deepcopy(self.r.store.state)
        context = proposed.travel['instance']
        context['hp'].pop(str(actor), None)
        context['dead'] = [defeated for defeated in context['dead']
                           if defeated != actor]
        self.r._commit(proposed)
        self.r.dungeon_units.pop(actor, None)
        clone['visible'] = False
        return build_npc_leave(actor)

    def _change_phase(self):
        hp, maximum = self.boss['hp']
        if hp <= 0:
            return self.cleanup()
        if self.phase == 1 and hp * 100 <= maximum * 70:
            packets = self.cleanup_p1()
            self.phase = 2
            self.ninpo_deadline = self.r.clock() + NINPO_DURATION
            self.ninpo_true_slot = self.r.rng.randrange(4)
            self.ninpo_true_actor = actor_id(self.r.instance, 960 + self.ninpo_true_slot)
            self._start_paper_doll_phase(2, self.r.clock())
            self.r.emit('dungeon_tengyuan_ninpo_started', instance=self.r.instance,
                        deadline=self.ninpo_deadline)
            packets.extend(self.r._notice(
                '藤原安圣：忍法·异色开始，四个分身中3假1真，90秒内破定真身。'))
            return packets
        if self.phase == 2 and hp * 100 <= maximum * 40:
            packets = self._remove_ninpo_clones()
            packets.extend(self.cast_visuals.end('paper',0x200))
            self.phase = 3
            self._start_paper_doll_phase(3, self.r.clock())
            self.r.emit('dungeon_tengyuan_phase_three', instance=self.r.instance,
                        ninpo_solved=self.ninpo_solved)
            return packets
        return []

    def hit_committed(self, node):
        if node is self.boss:
            return self._change_phase()
        clone = self.ninpo_clones.get(node['actor'])
        if self.phase != 2 or clone is not node or node['actor'] in self.ninpo_broken:
            return []
        if node['dingli'][0] > 0:
            return []
        actor = node['actor']
        self.ninpo_broken.add(actor)
        leave = self._retire_ninpo_clone(actor, clone)
        if actor == self.ninpo_true_actor:
            self.ninpo_solved = True
            self.ninpo_deadline = None
            packets = self._remove_ninpo_clones()
            self.r.emit('dungeon_tengyuan_ninpo_solved', instance=self.r.instance,
                        actor=actor)
            return [leave, *packets,
                    *self.r._notice('藤原安圣真身已破定，忍法·异色破解。')]
        self.pending_explosion = actor
        self.r.emit('dungeon_tengyuan_false_clone_broken', instance=self.r.instance,
                    actor=actor, damage=NINPO_FAKE_DAMAGE)
        return [leave, *self.r._notice(
            '假分身破定，爆炸即将命中全屏。')]

    def cleanup_p1(self):
        packets = []
        if self.pending is not None:
            self.r.terrain.cancel_height(self.pending[0])
            self.pending = None
        if self.cast is not None:
            packets.extend(self.cast_visuals.end('dash',0x200))
            self.cast = None
        if self.visible_actor is not None:
            packets.append(build_npc_leave(self.visible_actor))
            self.visible_actor = None
        return packets

    def _spawn_ninpo_clones(self):
        clones = {}
        for slot, template in enumerate(NINPO_CLONES):
            attrs = _attributes(template)
            wire = self.wires[slot]
            physical = self.corners[slot]
            boss_id = 960 + slot
            actor = actor_id(self.r.instance, boss_id)
            maximum = int(attrs['nMAX_HP'])
            dingli = int(attrs['nMAX_DINGLI'])
            row = dict(boss_id=boss_id, template_id=template,
                       name=f'藤原安圣·{("赤","青","金","白")[slot]}色分身',
                       level=int(attrs['nLevel']), max_hp=maximum,
                       skills=[233453, 233470, 233475],
                       original_definition={'attributes': attrs},
                       position=dict(x=wire[0], y=wire[1], z=wire[2], layer=wire[3]))
            clones[actor] = dict(actor=actor, row=row, hp=(maximum, maximum),
                                 dingli=(dingli, dingli), physical=physical, wire=wire,
                                 visible=True, enemy=True, aggro=True, phase=0,
                                 skill_ready={}, skill_index=0, last_move=self.r.clock())
        proposed = copy.deepcopy(self.r.store.state)
        context = proposed.travel['instance']
        context['hp'].update({str(actor): list(node['hp']) for actor, node in clones.items()})
        self.r._commit(proposed)
        self.ninpo_clones = clones
        self.r.dungeon_units.update(clones)
        self.ninpo_spawned = True
        packets = []
        for node in clones.values():
            attrs = node['row']['original_definition']['attributes']
            x, y, z, layer = node['wire']
            npc = NpcSpawn(node['actor'], node['row']['template_id'], x, y, z,
                           layer=layer, name=node['row']['name'], level=node['row']['level'],
                           hp=node['hp'], camp=int(attrs['dwGang']),
                           nature=int(attrs['dwAttitude']))
            packets.extend((build_npc_spawn(npc),
                            build_unit_powers(node['actor'], hp=node['hp'],
                                              dingli=node['dingli'])))
        self.r.emit('dungeon_tengyuan_ninpo_clones_spawned', instance=self.r.instance,
                    actors=list(clones))
        return packets

    def _poll_ninpo(self, now):
        if self.pending_explosion is not None:
            sample = self.r._sample()
            if sample is None:
                return []
            actor = self.pending_explosion
            hit = FalseCloneHit(self, self.serial, (actor,), sample[0],
                                NINPO_FAKE_DAMAGE, source_actor=actor)
            return self.r._attack(sample[0], environment=hit)
        if self.ninpo_solved or self.ninpo_failed:
            return []
        if now >= self.ninpo_deadline:
            self.ninpo_failed = True
            packets = self._remove_ninpo_clones()
            self.r.emit('dungeon_tengyuan_ninpo_failed', instance=self.r.instance,
                        reason='timeout')
            return [*packets, *self.r._notice(
                '忍法·异色90秒结束，未能破定真身，本轮机制失败。')]
        if not self.ninpo_spawned:
            if self.corners is None:
                if self.pending is not None and self._resolve_corners(now):
                    return self._spawn_ninpo_clones()
                sample = self.r._sample()
                if sample is not None and self.pending is None:
                    self._request_corners(now, sample)
                return []
            return self._spawn_ninpo_clones()
        return []

    def holding(self):
        return self.cast is not None

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def contacts(self, position):
        if self.cast is None or position[3] != self.cast['start'][3]:
            return ()
        start, end = self.cast['start'], self.cast['end']
        if abs(position[2] - (start[2] + end[2]) / 2) > HEIGHT:
            return ()
        dx, dy = end[0] - start[0], end[1] - start[1]
        scale = max(0., min(1., ((position[0] - start[0]) * dx
                                 + (position[1] - start[1]) * dy) / (dx * dx + dy * dy)))
        nearest = start[0] + scale * dx, start[1] + scale * dy
        if math.dist(position[:2], nearest) > STRIKE_WIDTH:
            return ()
        return (self.clone['actor'],)

    def _request_corners(self, now, sample):
        origin = self.boss['spawn_physical']
        points = ((origin[0] - HALF_WIDTH, origin[1] - HALF_HEIGHT),
                  (origin[0] + HALF_WIDTH, origin[1] - HALF_HEIGHT),
                  (origin[0] + HALF_WIDTH, origin[1] + HALF_HEIGHT),
                  (origin[0] - HALF_WIDTH, origin[1] + HALF_HEIGHT))
        layout = [dict(key=f'tengyuan:{self.token}:{i}', x=round(x), y=round(y),
                       layer=self.boss['wire'][3]) for i, (x, y) in enumerate(points)]
        request = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.map_id,
                                         layout, sample[1][2])
        if request is not None:
            self.pending = request, now + POINT_TIMEOUT, layout

    def _resolve_corners(self, now):
        request, deadline, layout = self.pending
        result = self.r.terrain.take(request)
        if result is None:
            if now >= deadline:
                self.pending = None
            return False
        if result.get('scene', self.r.scene) != self.r.scene or result.get('timeout'):
            self.pending = None
            return False
        answers = {row['key']: row for row in result['points'] if row['ok']}
        if len(answers) != len(layout):
            self.pending = None
            return False
        for point in layout:
            row = answers[point['key']]
            if ((row['x'], row['y'], row.get('layer', point['layer'])) !=
                    (point['x'], point['y'], point['layer'])
                    or not all(type(row[key]) in (int, float) and math.isfinite(row[key])
                               for key in ('physical_z', 'wire_z'))
                    or not 0 <= round(row['wire_z']) < 2**24):
                self.pending = None
                return False
        self.corners = tuple((row['x'], row['y'], row['physical_z'],
                              row.get('layer', point['layer']))
                             for point in layout for row in (answers[point['key']],))
        self.wires = tuple((row['x'], row['y'], round(row['wire_z']),
                            row.get('layer', point['layer']))
                           for point in layout for row in (answers[point['key']],))
        self.pending = None
        return True

    def _make_clone(self, slot):
        template = CLONES[slot]
        attrs = _attributes(template)
        current, next_corner = self.corners[slot], self.corners[(slot + 1) % len(CLONES)]
        start, end = current, next_corner
        row = dict(boss_id=950 + slot, template_id=template, name=attrs['szName'],
                   level=int(attrs['nLevel']), max_hp=int(attrs['nMAX_HP']),
                   skills=list(SKILLS[slot]), original_definition={'attributes': attrs},
                   position=dict(x=self.wires[slot][0], y=self.wires[slot][1],
                                 z=self.wires[slot][2], layer=self.wires[slot][3]))
        actor = actor_id(self.r.instance, row['boss_id'])
        maximum = row['max_hp']
        self.clone = dict(actor=actor, row=row, hp=(maximum, maximum),
                          dingli=(int(attrs['nINIT_DINGLI']), int(attrs['nMAX_DINGLI'])),
                          physical=start, wire=self.wires[slot], visible=True,
                          skill_index=0)
        direction = math.atan2(end[1] - start[1], end[0] - start[0])
        return direction

    def _spawn_packets(self):
        clone = self.clone
        attrs = clone['row']['original_definition']['attributes']
        x, y, z, layer = clone['wire']
        npc = NpcSpawn(clone['actor'], clone['row']['template_id'], x, y, z,
                       layer=layer, name=clone['row']['name'], level=clone['row']['level'],
                       hp=clone['hp'], camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
        return [build_npc_spawn(npc), build_unit_powers(clone['actor'], hp=clone['hp'],
                                                        dingli=clone['dingli'])]

    def _dash_event(self, kind):
        draft = copy.deepcopy(self.r.store.state)
        context = draft.travel['instance']
        receipt = f'tengyuan:{self.r.instance}:{self.token}:{self.serial}:dash-{kind}'
        context['casts'] = (context['casts'] + [receipt])[-256:]
        self.r._commit(draft)

    def _open_attack(self, now):
        self._dash_event('open')
        now = self.r.clock()
        if self.visible_actor is not None:
            packets = [build_npc_leave(self.visible_actor)]
            self.visible_actor = None
        else:
            packets = []
        direction = self._make_clone(self.slot)
        actor = self.clone['actor']
        skill = SKILLS[self.slot][self.round]
        start = self.corners[self.slot]
        end = self.corners[(self.slot + 1) % len(CLONES)]
        self.cast = dict(slot=self.slot, round=self.round, skill=skill,
                         start=start, end=end, direction=direction, due=now + CAST_TIME)
        packets.extend(self._spawn_packets())
        packets.append(self.cast_visuals.begin(self.r,'dash',skill,actor,routine=0x21,direction=direction))
        if self.wires[self.slot][:2] != self.wires[(self.slot + 1) % len(CLONES)][:2]:
            packets.append(build_npc_move(actor, self.wires[self.slot],
                self.wires[(self.slot + 1) % len(CLONES)], direction, speed=MOVE_SPEED))
        self.visible_actor = actor
        self.r.emit('dungeon_tengyuan_clone_entered', instance=self.r.instance,
                    round=self.round + 1, position=self.slot + 1, template=self.clone['row']['template_id'])
        return packets

    def _finish_attack(self, now):
        cast = self.cast
        packets = []
        sample = self.r._sample()
        if sample is not None and self.contacts(sample[0]):
            actor = self.clone['actor']
            hit = DashHit(self, self.serial, (actor,), sample[0], 0,
                          skill_id=cast['skill'], source_actor=actor,
                          ordinary_skill=cast['skill'])
            packets.extend(self.r._attack(sample[0], environment=hit))
            if hit.receipt not in self.r.context['casts']:
                return packets
        else:
            self._dash_event('miss')
            self.serial += 1
        now = self.r.clock()
        self.clone['physical'] = self.corners[(cast['slot'] + 1) % len(CLONES)]
        self.clone['wire'] = self.wires[(cast['slot'] + 1) % len(CLONES)]
        packets.extend(self.cast_visuals.end('dash',0x400))
        self.cast = None
        self.slot += 1
        if self.slot == len(CLONES):
            self.slot = 0
            self.round += 1
            if self.round == len(SKILLS[0]):
                self.round = 0
                self.next_wave = now + WAVE_GAP
                self.r.emit('dungeon_tengyuan_octagonal_charge_completed',
                            instance=self.r.instance, rounds=len(SKILLS[0]))
                packets.extend(self.r._notice('藤原安圣：鬼兵八合阵两轮冲锋结束。'))
        self.next_action = now + STRIKE_GAP
        return packets

    def cleanup(self):
        packets = self.cleanup_p1()
        packets.extend(self._remove_ninpo_clones())
        packets.extend(self.cast_visuals.clear())
        self.paper_doll_mark = None
        self.stopped = True
        return packets

    def poll(self):
        if self.stopped:
            return []
        if not self.active():
            return self.cleanup()
        packets = self._change_phase()
        if self.stopped:
            return packets
        if self.phase == 3:
            if not self.boss['aggro']:
                return packets
            return packets + self._poll_paper_doll(self.r.clock())
        if self.phase == 2:
            if not self.boss['aggro']:
                return packets
            now = self.r.clock()
            packets.extend(self._poll_ninpo(now))
            packets.extend(self._poll_paper_doll(now))
            return packets
        if not self.boss['aggro']:
            return packets
        now = self.r.clock()
        packets.extend((*self._poll_hesitation(now), *self._poll_shield(now)))
        if self.started is None:
            self.started = now
            self.next_wave = now + FIRST_WAVE
        if self.pending is not None:
            if not self._resolve_corners(now):
                return packets
            self.next_action = max(self.next_action or 0, now)
        if self.corners is None:
            if now < self.next_wave or self.pending is not None:
                return packets
            sample = self.r._sample()
            if sample is None:
                return packets
            self._request_corners(now, sample)
            return packets
        if self.cast is not None:
            if now < self.cast['due']:
                return packets
            return packets + self._finish_attack(now)
        if now < (self.next_action or self.next_wave):
            return packets
        if self.round == 0 and self.slot == 0 and now < self.next_wave:
            return packets
        return packets + self._open_attack(now)
