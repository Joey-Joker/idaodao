"""出行委任的原任务追踪、寻访交谈与两段采集。"""
import hashlib
import time

import entity_protocol as entities
import family_manor_quests as manor
import family_protocol as family
import quest_protocol as quests
from family_commission import active_field, field_resources
from jingmai_protocol import build_xiuwei_sync
from native_purchase_store import PurchaseError
from native_social import SocialError
from native_system_chat import build_system_chat
from skill_protocol import request_body
from static.dungeons.build_all_entry_world import merge_world_catalog

VIEW_RADIUS = 20_000


class FieldWork:
    def __init__(self, coordinator, social, tracker, tasks, *, monotonic):
        self.c, self.social, self.tracker, self.mono = coordinator, social, tracker, monotonic
        self.mall = social.mall
        self.tasks = tasks
        self.entities = field_resources()['entities']
        self.scope = self.query = self.pending = None
        self.ground = {}
        self.visible = {}

    def snapshot(self):
        return self.tracker.snapshot(self.mall.store.state)

    def _chat(self, text):
        return build_system_chat(text, server_time=int(self.mall.store.wall_clock()))

    def _world(self, quest):
        travel = self.mall.store.state.travel
        return (self.c.scene_ready and travel['pending'] is None and travel['instance'] is None
                and self.c.npcs.map_id == quest['map_id'] == self.c.travel.location['map_id'])

    def _context(self, task):
        if task is None:
            return None
        quest = self.tasks[str(task['quest'])]
        if len(quest['targets']) == 2 and self._world(quest):
            return (self.c.npcs.scene, task['token'], task['point'])
        return None

    def cancel_collection(self):
        if self.pending is None:
            return []
        rid, skill, _ = self.pending
        self.pending = None
        return [entities.build_collect_phase(skill, self.mall.actor, rid, 0x200),
                entities.build_activate_notify(rid, self.mall.actor, -1)]

    def close_scene(self):
        packets = [*self.cancel_collection(), *(entities.build_leave(rid) for rid in self.visible)]
        self.scope = self.query = None
        self.ground.clear()
        self.visible.clear()
        return packets

    def observe_movement(self, movement):
        return self.cancel_collection() if movement.moving else []

    def observe_casts(self, packets):
        if self.pending and any(len(packet) >= 24 and int.from_bytes(packet[4:8], 'big') == 0x15f
                                and int.from_bytes(packet[16:24], 'big') == self.mall.actor
                                and int.from_bytes(packet[12:16], 'big') != self.pending[1] for packet in packets):
            return self.cancel_collection()
        return []

    def _sample(self):
        npcs = self.c.npcs
        return npcs.terrain.player_sample(npcs.scene, self.mall.actor, npcs.map_id)

    def _near(self, point, sample, radius):
        return (sample is not None and sample['position'][3] == point['layer']
                and sum((a - b) ** 2 for a, b in zip(sample['physical_position'],
                        (point['x'], point['y'], self.ground[point['instance_id']]))) <= radius ** 2)

    def poll(self):
        packets = []
        task = self.field()
        scope = self._context(task)
        if scope != self.scope:
            packets.extend(self.close_scene())
            self.scope = scope
        if scope is None:
            return packets
        npcs = self.c.npcs
        if npcs.terrain is None:
            return packets
        quest = self.tasks[str(task['quest'])]
        step = int(bool(task['point']))
        template = quest['targets'][step]
        config = self.entities[str(template)]
        source = self.entities[str(quest['targets'][0])]['points']
        sample = self._sample()
        if self.query is not None:
            result = npcs.terrain.take(self.query)
            if result is not None:
                self.query = None
                if result.get('scene', scope[0]) == scope[0]:
                    self.ground.update((int(row['key']), round(row['physical_z'])) for row in result['points'] if row['ok'])
        candidates = [p for p in source if (not step or p['instance_id'] == task['point'])
                      and sample is not None and sample['position'][3] == p['layer']
                      and (sample['position'][0] - p['x']) ** 2 + (sample['position'][1] - p['y']) ** 2 <= VIEW_RADIUS ** 2]
        nearby = {}
        missing = []
        for point in candidates:
            instance = point['instance_id']
            if instance not in self.ground:
                missing.append(dict(key=str(instance), x=point['x'], y=point['y'], layer=point['layer']))
                continue
            digest = hashlib.sha256(f'offline-family-field:{self.mall.actor}:{scope}:{template}:{instance}'.encode()).digest()
            rid = (3 << 48) | int.from_bytes(digest[:6], 'big')
            nearby[rid] = point
            if rid not in self.visible:
                packets.append(entities.build_enter(entities.InteractEntity(template, rid, instance,
                    point['x'], point['y'], self.ground[instance], 0, layer=point['layer'],
                    direction=point['heading'], name=config['name'], owners=(self.mall.actor,))))
        if self.pending:
            rid, skill, finish_at = self.pending
            if rid not in nearby or not self._near(nearby[rid], sample, config['radius']) or self.mall.store.state.powers[0][0] <= 0:
                packets.extend(self.cancel_collection())
            elif self.mono() >= finish_at:
                try:
                    updates = self._advance(task, step, nearby[rid]['instance_id'])
                except (SocialError, PurchaseError, OSError) as error:
                    return [*packets, *self.cancel_collection(),
                            self._chat('外出委任保存失败，请重试。' if isinstance(error, OSError) else str(error))]
                self.pending = None
                packets.extend([entities.build_collect_phase(skill, self.mall.actor, rid, 0x400),
                                entities.build_activate_notify(rid, self.mall.actor, 0), *updates])
                packets.extend(entities.build_leave(old) for old in self.visible.keys() - nearby.keys())
                self.visible = nearby
                return [*packets, *self.close_scene()]
        packets.extend(entities.build_leave(rid) for rid in self.visible.keys() - nearby.keys())
        self.visible = nearby
        if missing and self.query is None:
            self.query = npcs.terrain.request(scope[0], self.mall.actor, quest['map_id'], missing, sample['position'][2])
        return packets

    def handle_request(self, mid, inner):
        if mid not in (0x17c, entities.ACTIVATE_REQ, *quests.REQUEST_IDS, quests.NPC_TALK_REQ):
            return None
        task = self.field()
        actor = self.mall.actor
        if mid == 0x17c and self.pending:
            try:
                body = request_body(mid, inner)
            except ValueError:
                return []
            if int.from_bytes(inner[16:24], 'big') != actor or body != b'\0':
                return []
            return self.cancel_collection()
        if mid == entities.ACTIVATE_REQ and self.visible:
            try:
                targets = entities.decode_activate(inner, actor)
            except ValueError:
                return []
            owned = [rid for rid in targets if rid in self.visible]
            if not owned:
                return None
            if len(targets) != 1 or self.scope != self._context(task):
                return []
            rid, = owned
            step = int(bool(task['point']))
            quest = self.tasks[str(task['quest'])]
            config = self.entities[str(quest['targets'][step])]
            if not self._near(self.visible[rid], self._sample(), config['radius']) or self.mall.store.state.powers[0][0] <= 0:
                return [entities.build_activate_notify(rid, actor, -1), self._chat('请靠近当前委任目标进行采集。')]
            if self.pending:
                return []
            skill, duration = config['skill'], config['duration']
            self.pending = (rid, skill, self.mono() + duration / 1000)
            return [entities.build_collect_phase(skill, actor, rid, 2, duration), self._chat(config['text'])]
        if mid not in (*quests.REQUEST_IDS, quests.NPC_TALK_REQ) or len(inner) < 32:
            return None
        qid = int.from_bytes(inner[28:32], 'big')
        if str(qid) not in self.tasks:
            return None
        response_ids = {quests.ACCEPT_REQ: quests.ACCEPT_RSP, quests.COMMIT_REQ: quests.COMMIT_RSP, quests.CANCEL_REQ: quests.CANCEL_RSP}
        response_id = response_ids.get(mid)
        try:
            if mid == quests.NPC_TALK_REQ:
                _, npc, index = quests.decode_talk(inner, actor)
                quest = self.tasks[str(qid)]
                npcs = self.c.npcs
                if task is None or task['quest'] != qid or len(quest['targets']) != 1 or index != 0 or not self._world(quest):
                    raise SocialError('当前对话不属于已接取的出行委任。')
                point = npcs.interaction_point(npc)
                if npcs.talking != npc or point is None or point['template_id'] != quest['targets'][0]:
                    raise SocialError('请在原地与任务要求的NPC交谈。')
                return self._advance(task, 0, 0)
            quests.decode_request(inner, actor)
            if mid == quests.CANCEL_REQ and task is not None and task['quest'] == qid:
                return self._abandon(task, inner)
            return [quests.build_result(response_id, qid, -1), self.snapshot()]
        except (ValueError, OSError) as error:
            return ([quests.build_result(response_id, qid, -1)] if response_id else []) + [
                self._chat('外出委任保存失败，请重试。' if isinstance(error, OSError) else str(error))]


class FamilyFieldWork(FieldWork):
    def __init__(self, coordinator, social, tracker, *, monotonic=time.monotonic):
        catalog = field_resources()
        super().__init__(coordinator, social, tracker, catalog['quests'], monotonic=monotonic)
        extra = {10012: (catalog['npcs'], dict(npcs={}))}
        for mid in (10006, 10009):
            extra[mid] = (dict(map_id=mid, npcs=[], definitions={}), dict(npcs={}))
        self.c.npcs.catalog = merge_world_catalog(self.c.npcs.catalog, extra)

    def field(self):
        store = self.mall.store
        return active_field(store.state.social, store.wall_clock())

    def _advance(self, task, index, point):
        completed = self.social.advance_field_commission(task, point)
        qid = task['quest']
        packets = [quests.build_events(((1, (qid, index, 1, None)),))]
        if completed is not None:
            awards, prizes = completed
            self.mall._restore()
            packets.extend([quests.build_result(quests.COMMIT_RSP, qid, 0),
                            family.build_commission_result(family.QUEST_COMMIT_REQ, {}, awards=awards),
                            family.build_commission_list(None), *self.mall.snapshot_packets(),
                            build_xiuwei_sync(self.mall.store.state.wallets['xiuwei']), *prizes])
            weekly = self.mall.store.state.weekly_calendar
            if weekly['week']:
                packets.extend(self.c.calendar.weekly.packets(weekly))
        return [*packets, self.snapshot()]

    def _abandon(self, task, inner):
        qid = task['quest']
        token = hashlib.sha256((self.mall.nonce + ':').encode() + inner).hexdigest()
        self.social.commission_action('cancel', {'quest': qid}, token)
        if self.field() is not None:
            return [quests.build_result(quests.CANCEL_RSP, qid, -1), self.snapshot()]
        return [*self.close_scene(), quests.build_result(quests.CANCEL_RSP, qid, 0, journal=((30, (qid,)),)),
                family.build_commission_list(None), self.snapshot()]


class ManorFieldWork(FieldWork):
    def __init__(self, coordinator, social, tracker, *, monotonic=time.monotonic):
        super().__init__(coordinator, social, tracker, manor.rules()['linked'], monotonic=monotonic)
        self.expired = None

    def field(self):
        store = self.mall.store
        active = manor.live_field(store.state.social, store.wall_clock())
        if active is not None:
            return dict(quest=active['related'], point=active['point'], manor=active,
                        token=(active['family'], active['quest'], active['expires'], tuple(active['membership'])))
        return None

    def _advance(self, task, index, point):
        active = task['manor']
        updates = self.social.manage_manor_quest(manor.SUBMIT_REQ, slot=active['slot'], quest=active['quest'],
                                                 field_goal=(active, point))
        qid = task['quest']
        packets = [quests.build_events(((1, (qid, index, 1, None)),))]
        if updates:
            packets.extend([quests.build_result(quests.COMMIT_RSP, qid, 0), *updates])
        return [*packets, self.snapshot()]

    def _abandon(self, task, inner):
        qid = task['quest']
        updates = self.social.manage_manor_quest(manor.DISCARD_REQ, slot=task['manor']['slot'])
        return [*self.close_scene(), quests.build_result(quests.CANCEL_RSP, qid, 0, journal=((30, (qid,)),)),
                *updates, self.snapshot()]

    def poll(self):
        packets = super().poll()
        if not self.c.scene_ready:
            return packets
        store = self.mall.store
        social = store.state.social
        state = social['manor_quest']
        active = state['active']
        now = int(store.wall_clock())
        if (active is not None and 'related' in active and active['family'] == social['family_id']
                and now >= active['expires']):
            identity = active['related'], active['expires']
            if identity != self.expired:
                self.expired = identity
                qid = active['related']
                projected = manor.state(state, now, active['family'], active['membership'])
                packets.extend([quests.build_result(quests.CANCEL_RSP, qid, 0, journal=((30, (qid,)),)),
                                manor.info(projected, now), self.snapshot(), self._chat('您的地盘委任任务已经超时。')])
        return packets
