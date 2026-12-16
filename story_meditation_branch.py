"""唐门、神威原修行引导独立保存，不占用出门主线进度。"""
from copy import deepcopy
import hashlib
import json
from math import ceil, radians
from pathlib import Path
import re

import actor_experience_state
from actor_experience_rewards import commit_reward, ExperienceDeliveryError
from native_system_chat import build_system_chat
import quest_protocol as quest


DATA = json.loads((Path(__file__).parent / 'static/story_meditation_branch.json').read_text('utf8'))
TASKS = {int(qid): definition for qid, definition in DATA['tasks'].items()}
BY_CAREER = {definition['career']: qid for qid, definition in TASKS.items()}
FIELD = 'meditation'
RSP = {quest.ACCEPT_REQ: quest.ACCEPT_RSP, quest.CANCEL_REQ: quest.CANCEL_RSP,
       quest.COMMIT_REQ: quest.COMMIT_RSP}


def validate(row):
    if (type(row) is not dict or set(row) != {'quest', 'since', 'bits', 'committed', 'receipt'}
            or type(row['quest']) is not int or row['quest'] not in TASKS
            or type(row['since']) is not int or not 0 < row['since'] < 2**31
            or type(row['bits']) is not int or row['bits'] not in (0, 1)
            or type(row['committed']) is not list
            or row['committed'] not in ([], [row['quest']])
            or any(type(qid) is not int for qid in row['committed'])
            or row['committed'] and row['bits'] != 1
            or type(row['receipt']) is not list or len(row['receipt']) != len(row['committed'])
            or any(type(token) is not str or re.fullmatch(r'[0-9a-f]{32}\.[0-9a-f]{64}', token) is None
                   for token in row['receipt'])):
        raise ValueError('门派修行引导进度或奖励回执无效')


def reward_tokens(primary):
    return primary[FIELD]['receipt'] if FIELD in primary else ()


def snapshot(row, level):
    qid = row['quest']
    if qid in row['committed']:
        return [], set(row['committed'])
    accepted = quest.AcceptedQuest(qid, TASKS[qid]['group'], row['since'], row['since'],
                                  0, 1, (row['bits'], 0, 0, 0, 0, 0, 0, 0), level, 0, 0)
    return [accepted], set(row['committed'])


def add_npcs(catalog):
    for definition in TASKS.values():
        npc = definition['npc']
        mid = definition['map_id']
        manifest, _ = catalog.setdefault(mid, (dict(map_id=mid, npcs=[], definitions={}), dict(npcs={})))
        existing = next((p for p in manifest['npcs'] if p['instance_id'] == npc['instance_id']), None)
        if existing is not None:
            if existing['template_id'] != npc['template_id']:
                raise ValueError(f'修行师傅与原地图实例冲突 {mid}/{npc["instance_id"]}')
            continue
        manifest['npcs'].append(dict(instance_id=npc['instance_id'], template_id=npc['template_id'],
                                     position=dict(npc['position']), layer=npc['layer'],
                                     heading=radians(npc['direction']), fixed_height=True))
        manifest['definitions'].setdefault(str(npc['template_id']), dict(npc['definition']))


class MeditationBranch:
    def __init__(self, quick):
        self.quick = quick

    def prepare(self, state):
        from story_opening import story_path

        primary = state.story_opening
        if not primary or FIELD in primary or self.quick.role['career'] not in BY_CAREER:
            return False
        qid = BY_CAREER[self.quick.role['career']]
        path = story_path(primary['quest'], primary.get('route'), late_pool=primary.get('late_pool', False))
        if TASKS[qid]['prerequisite'] not in path[:path.index(primary['quest'])]:
            return False
        primary[FIELD] = dict(quest=qid, since=ceil(self.quick.clock()), bits=0, committed=[], receipt=[])
        return True

    def _reject(self, rsp, qid, error):
        quick = self.quick
        return ([quest.build_result(rsp, qid, -1)] if rsp else []) + [
            build_system_chat(str(error), server_time=int(quick.clock())), quick.snapshot(quick.mall.store.state)]

    def handle(self, mid, inner, qid):
        if qid not in TASKS or mid not in (*quest.REQUEST_IDS, quest.NPC_TALK_REQ):
            return None
        quick = self.quick
        mall = quick.mall
        store = mall.store
        rsp = RSP.get(mid)
        try:
            request = (quest.decode_talk(inner, mall.actor) if mid == quest.NPC_TALK_REQ
                       else quest.decode_request(inner, mall.actor))
        except ValueError as error:
            return self._reject(rsp, qid, error)
        state = deepcopy(store.state)
        row = state.story_opening.get(FIELD)
        definition = TASKS[qid]
        if (not row or row['quest'] != qid or qid in row['committed']
                or quick.role['career'] != definition['career']
                or not quick.c.scene_ready or state.travel['pending']):
            return self._reject(rsp, qid, '请先完成当前门派修行引导。')
        if mid == quest.NPC_TALK_REQ:
            requested, actor, index = request
            world = quick.c.npcs
            target = definition['targets'][0]
            point = world.interaction_point(actor)
            if (requested != qid or index != target['index'] or world.talking != actor or not point
                    or world.map_id != definition['map_id'] or state.travel['instance']
                    or (point['template_id'], point['instance_id']) != (target['target'], target['instance'])):
                return self._reject(rsp, qid, '请走近本门修行师傅并与其交谈。')
            if row['bits']:
                return [quick.snapshot(store.state)]
            row['bits'] = 1
            try:
                store._commit(state)
            except OSError as error:
                return self._reject(rsp, qid, error)
            return [quest.build_events([(1, (qid, 0, 1, None))])]
        _, requested, entry, mask = request
        if mid != quest.COMMIT_REQ or requested != qid or entry != (0, ()) or mask or row['bits'] != 1:
            return self._reject(rsp, qid, '当前修行引导会自动接取，请先与本门师傅交谈。')
        token = quick.nonce + '.' + hashlib.sha256(inner).hexdigest()
        actor_experience_state.credit(state, quick.role, definition['reward']['experience'])
        row['committed'].append(qid)
        row['receipt'].append(token)
        try:
            packets = commit_reward(mall, quick.role, state, 'story', token, quick.c.experience)
        except ExperienceDeliveryError as error:
            return [quest.build_result(rsp, qid, 0), quick.snapshot(store.state),
                    build_system_chat(str(error), server_time=int(quick.clock()))]
        except OSError as error:
            return self._reject(rsp, qid, error)
        mall._restore()
        return [quest.build_result(rsp, qid, 0), *packets,
                actor_experience_state.packet(store.state, quick.role), quick.snapshot(store.state)]
