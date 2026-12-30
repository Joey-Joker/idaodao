"""共享阿筑成员的本人Actions/EventRead窗口，不持有可写首领HP池。"""
import copy
import uuid

from native_dungeon_azhu import Azhu, resources
from npc_position_history import HistoryPaused


def initial(member, hub, anchor):
    return dict(version=4, kind='langke_azhu_member', boss_id=1,
        party=dict(instance=member.instance, actor=member.lease.actor, lease=member.lease.token,
                   source_actor=hub.source['actor'], generation=hub.generation),
        state=dict(generation=hub.generation, epoch=anchor.after.epoch, serial=0,
                   elapsed=0, started=False, closed=member.runtime.store.state.powers[0][0] == 0,
                   reason='player-death' if member.runtime.store.state.powers[0][0] == 0 else None, paused=False,
                   position=list(anchor.after.physical), sample_sequence=0,
                   received_ns=anchor.after.received_ns, stacks=0, stacks_until=0, fan_hits={}))


def validate_saved(mechanics, instance, *, actor, player_hp):
    from native_dungeon_azhu_state import fields, integer, number, point
    import re
    fields(mechanics, ('version', 'kind', 'boss_id', 'party', 'state'), '成员机关')
    if (mechanics['version'], mechanics['kind'], mechanics['boss_id']) != (4, 'langke_azhu_member', 1):
        raise ValueError('共享阿筑成员存档类型不符')
    if instance['map_id'] not in (11617, 11618):
        raise ValueError('共享阿筑成员存档地图不符')
    p = mechanics['party']
    fields(p, ('instance', 'actor', 'lease', 'source_actor', 'generation'), '成员身份')
    if p['actor'] != actor or p['instance'] != instance['id']:
        raise ValueError('共享阿筑存档不属于本人原实例')
    integer(p['source_actor'], 1, 2**64 - 1, '共享来源actor')
    for key in ('lease', 'generation'):
        if type(p[key]) is not str or re.fullmatch('[0-9a-f]{32}', p[key]) is None:
            raise ValueError('共享阿筑成员生命标识不符')
    s = mechanics['state']
    fields(s, ('generation', 'epoch', 'serial', 'elapsed', 'started', 'closed', 'reason', 'paused',
               'position', 'sample_sequence', 'received_ns', 'stacks', 'stacks_until', 'fan_hits')
           + (('gold',) if 'gold' in s else ()), '成员状态')
    from native_azhu_party_gold import validate_inventory
    validate_inventory(s)
    if s['generation'] != p['generation']:
        raise ValueError('共享阿筑成员机关代次不符')
    for key in ('epoch', 'serial', 'sample_sequence', 'received_ns', 'stacks'):
        integer(s[key], 0, 2**63 - 1, key)
    for key in ('elapsed', 'stacks_until'):
        number(s[key], 0, 2**53 - 1, key)
    for key in ('started', 'closed', 'paused'):
        if type(s[key]) is not bool:
            raise ValueError('共享阿筑成员状态布尔不符')
    point(s['position'], '成员实际位置')
    if s['reason'] not in (None, 'player-death', 'exit') or s['closed'] != (s['reason'] is not None):
        raise ValueError('共享阿筑成员终态不符')
    if s['reason'] == 'player-death' and player_hp != 0:
        raise ValueError('共享阿筑成员死亡缺少原HP')
    if not s['closed'] and player_hp <= 0:
        raise ValueError('共享阿筑成员死亡未封存')
    if type(s['fan_hits']) is not dict or len(s['fan_hits']) > 32:
        raise ValueError('共享阿筑成员飞扇回执不符')
    for identity, until in s['fan_hits'].items():
        if type(identity) is not str or not identity.startswith(s['generation'] + ':'):
            raise ValueError('共享阿筑成员飞扇回执代次不符')
        number(until, s['elapsed'], s['elapsed'] + 6000, '飞扇到期')
    if (s['stacks'] == 0) != (s['stacks_until'] == 0):
        raise ValueError('共享阿筑成员易伤期限不符')


class Receiver(Azhu):
    def __init__(self, member):
        self.member = member
        self.r = member.runtime
        self.hub = member.encounter.azhu_party
        self.boss = copy.deepcopy(self.hub.source)
        self.source = resources()
        self.mid = str(member.encounter.map_id)
        self.spec = self.source['encounters'][self.mid]
        self.bound_scope = self.scope()
        self.query_token = uuid.uuid4().hex
        self.target_transition = None
        self.finished_serial = -1
        self._history_transitions = {}
        self._initializing = dict(before=self.r.store.state, draft=None, anchor=None, request=None)
        self._ready = False
        self._window = None
        self._previous = None
        self._boundary = None
        self._disposed = False
        self.portal_operations = {}

    def validate_source(self):
        self.hub.validate()
        member = self.member
        if (member.closed or not member.ready or member.runtime is not self.r
                or self.r.shared_npc is not member or self.r.document_mechanics is not self
                or self.scope() != self.bound_scope
                or self.boss != self.hub.source):
            raise ValueError('共享阿筑受方原成员/场景/来源已变化')

    def initializing_request(self, callback, *args):
        self.validate_source()
        init = self._initializing
        before = init['before']
        if self.r.store.state is not before:
            raise ValueError('共享阿筑成员初始化Store已变化')
        try:
            return callback(*args)
        finally:
            if self._initializing is init and self.r.store.state is not before:
                self.validate_source()
                if self.r.context != before.travel['instance']:
                    raise ValueError('共享阿筑成员初始化请求改变原实例')
                init['before'] = self.r.store.state
                init['draft'] = None

    def poll_initialize(self):
        self.validate_source()
        r = self.r
        init = self._initializing
        if r.store.state is not init['before']:
            raise ValueError('共享阿筑成员初始化原Store已变化')
        if self.member.delivered != self.member.encounter.generation:
            return []
        history = r.terrain.player_history
        if init['anchor'] is None:
            try:
                init['anchor'] = history.prepare_anchor()
            except HistoryPaused as error:
                if error.reason == 'no-sample':
                    return []
                raise
            init['draft'] = copy.deepcopy(r.store.state)
            init['draft'].travel['instance']['mechanics'] = initial(self.member, self.hub, init['anchor'])
        try:
            history.commit(init['anchor'], lambda: r._commit(init['draft']))
        except OSError:
            if r.store.state is not init['before']:
                raise
            with history.lifecycle, history.lock:
                if history.pending is not init['anchor'] or history.cursor is not None:
                    raise ValueError('共享阿筑成员初始化失败时首锚已变化')
                history.pending = None
            init['anchor'] = None
            init['draft'] = None
            raise
        self._ready = True
        self._initializing = None
        with self.hub.registry.lock:
            self.hub.record(self.member)
        self.hub.acknowledge(self.member, history.cursor.received_ns)
        self._capture_window()
        return []

    def active(self):
        return (self.ready and not self.closed and not self._disposed and not self.member.closed
                and self.r.active() and self.r.document_mechanics is self
                and self.r.store.state.powers[0][0] > 0)

    @property
    def round(self):
        return max(-1, int((self.state['elapsed'] - 65000) // 100000))

    def public(self):
        s = self.state
        return dict(generation=s['generation'], epoch=s['epoch'], serial=s['serial'],
                    elapsed=s['elapsed'], closed=s['closed'], paused=s['paused'], reason=s['reason'],
                    stacks=s['stacks'], stacks_until=s['stacks_until'])

    def project(self, npc, *, combat=None):
        return npc

    def cleanup(self, reason='exit'):
        if self._initializing is not None:
            self._initializing['request'] = ''
        result = super().cleanup(reason)
        with self.hub.registry.lock:
            self.hub.consumers.pop(self.member.lease.token, None)
            self.hub.trim()
        return result


def loaded(member):
    if not member.encounter.azhu_admission or member.is_owner or member.closed:
        return
    r = member.runtime
    hub = member.encounter.azhu_party
    current = r.document_mechanics
    if type(current) is Receiver and (hub is None or hub.closed or current.hub is not hub):
        r.c.scene_cleanup.extend(current.cleanup('shared-generation'))
        r.document_mechanics = None
        current = None
    if hub is None or hub.closed or member.encounter.npc is None:
        return
    if type(current) is Receiver and current.hub is hub and not current._disposed:
        return
    if type(current) is Receiver:
        r.c.scene_cleanup.extend(current.cleanup('shared-generation'))
    history = r.terrain.player_history
    if history is None:
        history = r.terrain.enable_player_history(r.c.npcs.scene, r.mall.actor, r.context['map_id'])
    elif history.cursor is not None:
        # 旧代次由真实共享NPC撤销后重建，禁止继续消费旧cursor。
        r.terrain.restart_player_history(history, lambda: None)
    r.document_mechanics = Receiver(member)
    with hub.registry.lock:
        hub.record(member)


def is_mechanic(value):
    return type(value) in (Azhu, Receiver)


def source_node(runtime):
    mechanic = getattr(runtime, 'document_mechanics', None)
    return mechanic.boss if type(mechanic) is Receiver else None
