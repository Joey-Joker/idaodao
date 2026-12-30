"""公孙灵单人红圈、浑脱挡线及西河火鸟。"""
import copy
from dataclasses import dataclass, replace
from functools import lru_cache
import json
import math
from pathlib import Path
import uuid

from native_dungeon_damage import DamageRejected, POLICY, quote_npc_attack
from native_dungeon_gongsun_dance import Dance, validate_saved as validate_dance
from native_dungeon_gongsun_river import River, validate_saved as validate_river
from native_dungeon_hazard import HazardHit
from skill_protocol import build_cast_visual_probe

MAPS = (11628, 11629)
FIELDS = {'token','round','serial','phase','started_ms','end_ms','red_due_ms',
          'red_status','ground_point','warning','hit_receipt'}
PHASES = ('opening','pending','done','closed')


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).resolve().parent / 'static/dungeons/tianyuan_gongsun_opening.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    return {k:v['value'] for k,v in resources()['rules'].items()}


def reset_draft(draft, at):
    context = draft.travel['instance']
    prior = context.get('gongsun_opening')
    started = round(at * 1000)
    context['gongsun_opening'] = dict(token=uuid.uuid4().hex,
        round=1 if prior is None else prior['round']+1,serial=0,phase='opening',
        started_ms=started,end_ms=started+rules()['opening_ms'],
        red_due_ms=started+rules()['first_red_ms'],red_status='waiting',
        ground_point=None,warning=None,hit_receipt=None,dance=None,river=None)


def validate_saved(state, context):
    if type(state) is not dict or set(state)-{'dance','river'} != FIELDS or context['map_id'] not in MAPS:
        raise ValueError('公孙灵开场存档字段/地图不符')
    if (type(state['token']) is not str or len(state['token']) != 32
            or any(c not in '0123456789abcdef' for c in state['token']) or state['phase'] not in PHASES):
        raise ValueError('公孙灵场次非法')
    for key in ('round','serial','started_ms','end_ms','red_due_ms'):
        if type(state[key]) is not int or state[key] < 0:
            raise ValueError('公孙灵计数/时刻非法 '+key)
    if (state['round'] < 1 or state['end_ms']-state['started_ms'] != rules()['opening_ms']
            or state['red_due_ms']-state['started_ms'] != rules()['first_red_ms']):
        raise ValueError('公孙灵开场期限非法')
    status = state['red_status']
    if status not in ('waiting','ground','warning','resolved','expired'):
        raise ValueError('公孙灵红圈状态非法')
    point = state['ground_point']
    if point is not None:
        if (type(point) is not dict or set(point) != {'key','x','y','layer'}
                or point['key'] != 'gsl:'+state['token']
                or any(type(point[k]) is not int for k in ('x','y','layer'))):
            raise ValueError('公孙灵地形来源非法')
        origin = resources()['boss_rows'][str(context['map_id'])]['position']
        if any(point[k] != origin[k] for k in ('x','y','layer')):
            raise ValueError('公孙灵红圈须绑定本图原首领中心')
    warning = state['warning']
    if warning is not None:
        if (type(warning) is not dict or set(warning) != {'position','wire','started_ms','due_ms'}
                or any(type(warning[k]) is not int for k in ('started_ms','due_ms'))
                or warning['due_ms']-warning['started_ms'] != rules()['windup_ms']
                or not state['red_due_ms'] <= warning['started_ms'] < state['end_ms']):
            raise ValueError('公孙灵预警期限非法')
        for field in ('position','wire'):
            values = warning[field]
            if (type(values) is not list or len(values) != 4
                    or any(type(v) not in (int,float) or not math.isfinite(v) for v in values)):
                raise ValueError('公孙灵预警坐标非法')
            if point is None or (values[0],values[1],values[3]) != (point['x'],point['y'],point['layer']):
                raise ValueError('公孙灵预警与地形点不符')
    if ((status in ('ground','warning')) != (point is not None)
            or (status == 'warning') != (warning is not None)
            or state['phase'] != 'opening' and status not in ('resolved','expired')):
        raise ValueError('公孙灵阶段/地形/预警不一致')
    receipt = state['hit_receipt']
    if receipt is not None and (type(receipt) is not str or not receipt.startswith('gongsun_opening:'+state['token']+':')):
        raise ValueError('公孙灵来袭回执非法')
    if (status == 'resolved') != (receipt is not None):
        raise ValueError('公孙灵结算状态缺少唯一回执')
    if state.get('dance') is not None and state.get('river') is not None:
        raise ValueError('公孙灵两套舞步不能同时结算')
    validate_dance(state.get('dance'),state,context['map_id'])
    validate_river(state.get('river'),state)


def damage_nodes():
    data = resources()
    rows = ((297005,data['skills']['297005']),(data['dance']['failure_skill'],data['dance']['failure_node']))
    nodes = {}
    for skill,row in rows:
        f = row['fields']
        nodes[str(skill)] = dict(id=skill,fields={k:f[k] for k in ('m_eLifeDamageType','m_nLifeDamageValue',
            'm_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'],distanceMax=f['m_nNeedsDistanceMax'],
                range=f['m_fSelectRange'],method=f['m_eSelectMethod'],modelType=f['m_eSelectModelType']),
            declared_subskills=[],cooldown=dict(length_ms=f['m_fCDLength']),cost_mp=f['m_nCostMP'],
            behavior_id=f['m_nBehaviorID'],has_logic=False,functions={},
            fixed_categories=[f['m_nCategory'+str(i)] for i in range(1,5)],original_row_sha256=row['sha256'],
            source='原技能伤害标量，开场与漏挡的选型及排程为本地规则')
    return nodes


@dataclass(frozen=True)
class GslHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    connected: bool = True
    schedule_ms: int = 0
    kind: str = 'red'

    @property
    def receipt(self):
        return f'gongsun_opening:{self.token}:{self.round}:{self.serial}:{self.kind}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.token != self.token or m.saved['round'] != self.round
                or m.saved['serial'] != self.serial
                or self.source is not m.boss or m.boss['hp'][0] <= 0):
            raise ValueError('公孙灵来袭场次/原来源已变化')
        if self.kind == 'red':
            if m.saved['red_status'] != 'warning':
                raise ValueError('公孙灵开场红圈已变化')
        elif self.kind == 'river_failure':
            m.river.validate_hit(self)
        else:
            m.dance.validate_hit(self)

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.ordinary_skill:
            plan = quote_npc_attack(self.skill_id,r._npc(self.source),defender,
                policy=POLICY,rng=r.rng,catalog_data=r._npc_data(),aggregate_combo=False,
                incoming=incoming,incoming_modifiers=incoming_modifiers,now=self.at)
        else:
            plan = HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan['hits'][0]['hit'] = self.connected
        plan.update(document_receipt=self.receipt,gongsun_opening_kind=self.kind,connected=self.connected)
        plan['notes'] = [dict(red='本地开场红圈采用297005伤害并经过职业防御。',
            dance_block='按本地挡线气血比例结算并经过职业防御。',
            dance_failure='本地漏挡全场攻击采用297025伤害并经过职业防御。',
            river_failure='本地火鸟漏线采用297025全场伤害并经过职业防御。')[self.kind]]
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('公孙灵来袭缺少同Store回执')


def current(runtime):
    mechanic = getattr(runtime,'document_mechanics',None)
    return mechanic if type(mechanic) is GongsunLing else None


class GongsunLing:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('公孙灵原模板不符')
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.ground_query = self.ground = None
        self.dance = Dance(self)
        self.river = River(self)
        self.closed = False
        self.history = []

    @property
    def saved(self):
        return self.r.context['gongsun_opening']

    @property
    def token(self):
        return self.saved['token']

    def at_ms(self):
        from native_career_action_read import now
        return round(now(self.r)*1000)

    def active(self):
        return (not self.closed and self.r.active() and self.r.boss is self.boss
                and self.r.store.state.powers[0][0] > 0 and self.boss['hp'][0] > 0)

    def project(self, npc):
        at = self.at_ms()
        if npc.actor_id==self.boss['actor'] and (self.dance.weak(at) or self.river.weak(at)):
            return replace(npc,stats=replace(npc.stats,block_rate=0,evasion_rate=0,tenacity=0))
        return npc

    def boss_phase(self, hp):
        health = hp[0]*100
        if health>hp[1]*self.dance.rules['min_hp_percent']:
            return 1
        return 2 if health>hp[1]*self.river.rules['final_hp_percent'] else 3

    def output_ms(self, hp=None):
        phase = self.boss_phase(self.boss['hp'] if hp is None else hp)
        return self.river.rules['final_output_ms'] if phase==3 else self.dance.rules['output_ms']

    def pattern(self, hp, at):
        phase = self.boss_phase(hp)
        if phase==1:
            return self.dance
        if phase==2:
            return self.river
        active,following = (self.dance,self.river) if self.dance.saved is not None else (self.river,self.dance)
        data = active.saved
        if data is not None and data['phase']=='output' and at>=data['due_ms']:
            return following
        return active

    def holding(self):
        return (self.saved['phase']=='opening' or self.dance.phase in ('lines','weak','failed')
            or self.river.phase in ('mark','aim','flight','weak','failed'))

    def close_state(self, state, phase):
        state.update(phase=phase,ground_point=None,warning=None,dance=None,river=None,
            red_status='resolved' if state['hit_receipt'] is not None else 'expired')

    def validate_store(self, draft):
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('gongsun_opening_pending')

    def prepare_stage(self, draft, *, resetting=False, rng=None):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        state = context['gongsun_opening']
        actor = str(self.boss['actor'])
        hp = context['hp'][actor]
        if hp[0] <= 0:
            self.close_state(state,'done')
        elif draft.powers[0][0] <= 0:
            self.close_state(state,'closed')
        elif self.boss_phase(hp)!=self.boss_phase(self.r.context['hp'][actor]):
            state.update(dance=None,river=None)

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        context = draft.travel['instance']
        state = context['gongsun_opening']
        at = round(hit.at*1000)
        if hit.kind == 'dance_block':
            state['dance'] = self.dance.settle_line(state['dance'],True,at)
        elif hit.kind in ('dance_failure','river_failure'):
            duration = self.output_ms(context['hp'][str(self.boss['actor'])])
            state['dance' if hit.kind=='dance_failure' else 'river'] = dict(phase='output',due_ms=at+duration)
        else:
            state.update(red_status='resolved',ground_point=None,warning=None,hit_receipt=hit.receipt)
            if self.at_ms() >= state['end_ms']:
                state['phase'] = 'pending'
        state['serial'] += 1
        self.prepare_stage(draft)
        return None

    def store_committed(self):
        context = self.r.context or {}
        state = context.get('gongsun_opening')
        if state is None or state['red_status'] != 'ground':
            self.cancel_ground()
        pattern = (self.pattern(context['hp'][str(self.boss['actor'])],self.at_ms())
            if state is not None and state['phase']=='pending' else None)
        for name,controller in (('dance',self.dance),('river',self.river)):
            if controller is not pattern:
                controller.cancel_ground()
            if self.pending is None and (state is None or state.get(name) is None):
                self.r.c.scene_cleanup.extend(controller.retire(0x200))

    def seal(self, draft, finish, *, kind, hit=None, plan=None):
        if self.pending is not None:
            raise ValueError('公孙灵已有待提交提案')
        self.pending = dict(before=self.r.store.state,draft=draft,content=copy.deepcopy(vars(draft)),
            finish=finish,kind=kind,hit=hit,plan=copy.deepcopy(plan),serial=self.saved['serial'],
            token=self.token,round=self.saved['round'],rng=self.r.rng.getstate(),flow=self.r.flow)
        return self.retry()

    def retry(self):
        p = self.pending
        if (self.r.store.state is not p['before'] or self.saved['serial'] != p['serial']
                or self.token != p['token'] or self.saved['round'] != p['round']
                or vars(p['draft']) != p['content']):
            raise ValueError('公孙灵原before/draft/完整内容已变化')
        if p['hit'] is not None:
            p['hit'].validate()
        rng, flow = self.r.rng.getstate(), self.r.flow
        self.r.rng.setstate(p['rng'])
        self.r.flow = p['flow']
        try:
            packets = p['finish']()
        except Exception:
            if self.r.store.state is p['before']:
                self.r.rng.setstate(rng)
                self.r.flow = flow
            raise
        if self.r.store.state is not p['draft']:
            raise ValueError('公孙灵安装尾段未提交原draft')
        if p['hit'] is not None:
            hit, plan = p['hit'], p['plan']
            row = dict(receipt=hit.receipt,at=hit.at,schedule_ms=hit.schedule_ms,
                committed_at=self.r.clock(),connected=hit.connected,damage=plan['damage'],
                incoming_damage=plan['incoming_damage'],hp_before=plan['expected_hp'],hp_after=plan['new_hp'])
            if hit.kind=='red':
                self.history.append(row)
                self.r.emit('gongsun_opening_hit_committed',**row)
            elif hit.kind=='river_failure':
                self.r.emit('gongsun_river_hit_committed',hit_kind=hit.kind,**row)
            else:
                self.r.emit('gongsun_dance_hit_committed',hit_kind=hit.kind,**row)
        if self.pending is p:
            self.pending = None
        self.issued = None
        if not self.closed:
            packets.extend(self.dance.publish())
            packets.extend(self.river.publish())
        return packets

    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('公孙灵原玩家阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation'] or cancelled(entry,phase)):
                raise ValueError('公孙灵原玩家阶段已变化')
            return finish()
        return self.seal(draft,install,kind='player_phase')

    def seal_hit(self, hit, draft, plan, incoming, control, finish, *, prepared_node):
        return self.seal(draft,finish,kind=hit.kind,hit=hit,plan=plan)

    def marker(self, kind, change, install=None):
        draft = copy.deepcopy(self.r.store.state)
        change(draft.travel['instance']['gongsun_opening'])
        context = draft.travel['instance']
        receipt = f'gongsun_opening:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:{kind}'
        context['casts'] = (context['casts']+[receipt])[-256:]
        context['gongsun_opening']['serial'] += 1
        self.prepare_stage(draft)
        def finish():
            self.r._commit(draft)
            self.r.emit('gongsun_opening_marker_committed',marker_kind=kind,receipt=receipt,
                state=copy.deepcopy(self.saved))
            return [] if install is None else install()
        return self.seal(draft,finish,kind=kind)

    def expired(self):
        return self.active() and self.saved['phase']=='opening' and self.at_ms() >= self.saved['end_ms']

    def cancel_ground(self):
        if self.ground_query is not None:
            self.r.terrain.cancel_height(self.ground_query)
        self.ground_query = self.ground = None

    def poll_ground(self):
        point = self.saved['ground_point']
        if self.ground is not None:
            return
        if self.ground_query is None:
            self.ground_query = self.r.terrain.request(self.r.scene,self.r.mall.actor,
                self.r.context['map_id'],[point],round(self.boss['wire'][2]))
            return
        answer = self.r.terrain.take(self.ground_query)
        if answer is None:
            return
        self.ground_query = None
        if answer.get('timeout'):
            return
        if answer['scene'] != self.r.scene:
            raise ValueError('公孙灵地形场景不符')
        row, = answer['points']
        if not row['ok']:
            return
        if (any(row[k] != point[k] for k in ('key','x','y','layer'))
                or not math.isfinite(row['physical_z']) or not 0 <= round(row['wire_z']) < 2**24):
            raise ValueError('公孙灵地形坐标非法')
        self.ground = dict(position=[row['x'],row['y'],row['physical_z'],row['layer']],
            wire=[row['x'],row['y'],round(row['wire_z']),row['layer']])

    def poll(self, *, position_ready=True):
        if self.expired() and self.pending is not None and self.pending['kind'] in ('ground_requested','red_warning'):
            if self.r.store.state is not self.pending['before']:
                raise ValueError('公孙灵截止不能撤销已提交尾段')
            self.pending = None
        if self.pending is not None:
            return self.retry()
        if not self.active():
            return []
        if self.expired():
            def install():
                self.cancel_ground()
                self.issued = self.read = self.read_signature = None
                return self.r._notice('开场红圈结束。')
            return self.marker('opening_end',lambda s:self.close_state(s,'pending'),install)
        sample = self.r._sample() if position_ready else None
        point = None if sample is None else sample[0]
        if point is not None and self.boss['aggro'] and math.dist(point[:3],self.boss['spawn_physical'][:3]) > int(self.boss['row']['original_definition']['attributes']['nChaseRange']):
            return self.r._reset_leash(point)
        if self.issued is not None:
            return self.r._attack(self.issued.position,environment=self.issued) if point is not None else []
        state, at = self.saved, self.at_ms()
        if state['phase'] == 'pending':
            return self.pattern(self.boss['hp'],at).poll(point,at)
        if point is None or state['phase'] != 'opening':
            return []
        if state['red_status']=='waiting' and at >= state['red_due_ms']:
            origin = resources()['boss_rows'][str(self.r.context['map_id'])]['position']
            ground = dict(key='gsl:'+self.token,**{k:origin[k] for k in ('x','y','layer')})
            return self.marker('ground_requested',lambda s:s.update(red_status='ground',ground_point=ground))
        if state['red_status']=='ground':
            self.poll_ground()
            if self.ground is None:
                return []
            warning = dict(self.ground,started_ms=at,due_ms=at+rules()['windup_ms'])
            def announce():
                self.cancel_ground()
                return [*self.r._notice('红圈半径15米，离开红圈躲避。'),
                    build_cast_visual_probe(rules()['skill_id'],self.boss['actor'],self.r.flow,
                        routine=0x101,caster_direction=0.)]
            return self.marker('red_warning',lambda s:s.update(red_status='warning',warning=warning),announce)
        if state['red_status']=='warning' and at >= state['warning']['due_ms']:
            center = state['warning']['position']
            connected = (point[3]==center[3] and abs(point[2]-center[2]) <= rules()['height_cm']
                and math.dist(point[:3],center[:3]) <= rules()['radius_cm'])
            hit = GslHit(self,state['serial'],(self.boss['actor'],),tuple(point),0,
                skill_id=rules()['skill_id'],source_actor=self.boss['actor'],
                ordinary_skill=rules()['skill_id'] if connected else 0,at=self.r.clock(),
                token=self.token,round=state['round'],connected=connected,schedule_ms=state['warning']['due_ms'])
            from native_juezhi_event_read import capture
            capture(self,hit)
            self.issued = hit
            return self.r._attack(hit.position,environment=hit)
        return []

    def snapshot(self):
        state = copy.deepcopy(self.saved)
        at = self.at_ms()
        warning = state['warning']
        text = {'lines':'按顺序挡五道剑气。站在当前舞魂与标记之间。',
            'weak':'公孙灵已虚弱。','failed':'有剑气未挡住，即将发动全场攻击。'}.get(self.dance.phase,'继续攻击公孙灵。')
        if self.river.saved is not None:
            text = {'mark':'西河之舞将在1秒后生成五个舞魂。','aim':'按顺序走近1至5号舞魂，接通火鸟路线。',
                'flight':'火鸟正沿路线飞行。','weak':'公孙灵已虚弱。',
                'failed':'火鸟漏过舞魂，即将发动全场攻击。'}.get(self.river.phase,text)
        if state['phase']=='opening':
            text = '开场15秒只发一次红圈。读条期间可继续输出并移动躲避。'
        due = (warning['due_ms'] if warning is not None else self.dance.saved['due_ms'] if self.dance.phase=='lines'
            else self.river.saved['due_ms'] if self.river.phase in ('mark','aim','flight') else None)
        return dict(kind='tianyuan_gongsun_opening',**state,title='公孙灵',operations=[],
            pending=self.pending is not None,mode='LOCAL_solo',participants=[self.r.mall.actor],
            remaining_ms=max(0,state['end_ms']-at),
            impact_remaining_ms=None if due is None else max(0,due-at),
            radius_cm=rules()['radius_cm'],unfinished=resources()['unfinished'],
            text=text)

    def reject_cast(self, skill):
        return '公孙灵正在提交本次结算' if self.pending is not None else None

    def accepted(self, key, cast):
        return []

    def bound(self):
        return False

    def prepare_control(self, hit, plan, incoming):
        return None

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def cleanup(self, *, send_leave=True):
        self.cancel_ground()
        self.dance.cancel_ground()
        self.river.cancel_ground()
        packets = self.dance.retire(0x200)+self.river.retire(0x200)
        self.pending = self.issued = self.read = self.read_signature = None
        self.closed = True
        return packets if send_leave else []
