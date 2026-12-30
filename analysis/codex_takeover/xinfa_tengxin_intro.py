"""原61951引导：150级接取、万象云中君交谈、原两项奖励原子提交。"""
from copy import deepcopy
import json
from math import ceil
from pathlib import Path

from native_purchase_store import Offer, transaction_lock
from native_system_chat import build_system_chat
import quest_protocol as quest

DATA=json.loads((Path(__file__).parent/'static/xinfa/quest61951_original_rules_20261130.json').read_text('utf8'))
QUEST=DATA['quest_id']
FIELD='tengxin_intro'
RSP={quest.ACCEPT_REQ:quest.ACCEPT_RSP,quest.COMMIT_REQ:quest.COMMIT_RSP,quest.CANCEL_REQ:quest.CANCEL_RSP}


def validate(row):
    if (type(row) is not dict or set(row)!={'since','bits','committed'}
            or type(row['since']) is not int or not 0<row['since']<2**31
            or type(row['bits']) is not int or row['bits'] not in (0,1)
            or type(row['committed']) is not bool or row['committed'] and row['bits']!=1):
        raise ValueError('无象衍心引导存档无效')


def prepare(state,role,now):
    progress=state.cultivation['xinfa']
    if role['level']<DATA['minimum_level'] or FIELD in progress:return False
    progress[FIELD]=dict(since=ceil(now),bits=0,committed=False)
    return True


def snapshot(progress,level):
    row=progress.get(FIELD)
    if row is None:return [],set()
    if row['committed']:return [],{QUEST}
    accepted=quest.AcceptedQuest(QUEST,DATA['group_id'],row['since'],row['since'],0,1,
        (row['bits'],0,0,0,0,0,0,0),level,0,0)
    return [accepted],set()


def quest_states(progress):
    row=progress.get(FIELD)
    return {str(QUEST):4} if row is not None and row['committed'] else {}


def add_npcs(catalog):
    npc=DATA['npc'];mid=npc['map_id'];tid=npc['template_id']
    manifest,functions=catalog.setdefault(mid,(dict(map_id=mid,npcs=[],definitions={}),dict(npcs={})))
    point=next((p for p in manifest['npcs'] if p['instance_id']==npc['instance_id']),None)
    if point is not None and point['template_id']!=tid:raise ValueError('无象衍心云中君与原地图实例冲突')
    if point is None:
        point=dict(instance_id=npc['instance_id'],template_id=tid,position=dict(npc['position']))
        manifest['npcs'].append(point)
    point.update(show_if_quest_accepted=QUEST,hide_if_quest_committed=QUEST)
    manifest['definitions'].setdefault(str(tid),dict(id=tid,name=npc['name'],type=1,level=npc['level'],
        avatar_id=npc['avatar_id'],selectable=1))
    functions['npcs'].setdefault(str(tid),dict(unconditional_roots=[]))


def handle(quick,mid,inner):
    rsp=RSP.get(mid);mall=quick.mall;store=mall.store
    def reject(message):
        return ([quest.build_result(rsp,QUEST,-1)] if rsp else [])+[
            build_system_chat(str(message),server_time=int(quick.clock())),quick.snapshot(store.state)]
    try:
        request=quest.decode_talk(inner,mall.actor) if mid==quest.NPC_TALK_REQ else quest.decode_request(inner,mall.actor)
    except ValueError as error:return reject(error)
    if mid==quest.CANCEL_REQ:return reject('无象衍心引导任务不可放弃。')
    with transaction_lock(store):
        progress=store.state.cultivation['xinfa'];row=progress.get(FIELD)
        if row is None or quick.role['level']<DATA['minimum_level'] or not quick.c.scene_ready or store.state.travel['pending']:
            return reject('请先达到150级并接取无象衍心引导。')
        if row['committed']:
            return ([quest.build_result(rsp,QUEST,0)] if rsp else [])+[quick.snapshot(store.state)]
        state=deepcopy(store.state);draft=state.cultivation['xinfa'][FIELD]
        if mid==quest.NPC_TALK_REQ:
            qid,actor,index=request;world=quick.c.npcs;point=world.interaction_point(actor);npc=DATA['npc']
            if (qid!=QUEST or index!=DATA['target_index'] or world.talking!=actor or point is None
                    or world.map_id!=npc['map_id'] or state.travel['instance']
                    or (point['template_id'],point['instance_id'])!=(npc['template_id'],npc['instance_id'])):
                return reject('请走近万象地图的云中君并完成交谈。')
            if row['bits']:return [quick.snapshot(store.state)]
            draft['bits']=1
            try:
                store.assert_current_save();store._commit(state)
            except (ValueError,OSError) as error:return reject(error)
            return [quest.build_events([(1,(QUEST,0,1,None))]),quick.snapshot(store.state)]
        _,qid,entry,mask=request
        if mid==quest.ACCEPT_REQ and qid==QUEST and entry==(0,()):
            return [quest.build_result(rsp,QUEST,0),quick.snapshot(store.state)]
        if mid!=quest.COMMIT_REQ or qid!=QUEST or entry!=(0,()) or mask or not row['bits']:
            return reject('请先完成与云中君的引导对话。')
        draft['committed']=True
        try:
            for reward in DATA['rewards']:
                store._deliver(state,Offer(f'quest.{QUEST}',reward['template_id'],reward['count'],'points',0,reward['flags']),1)
            store.assert_current_save();store._commit(state)
        except (ValueError,OSError) as error:return reject(error)
        mall._restore()
        return [quest.build_result(rsp,QUEST,0),*mall.snapshot_packets(),quick.snapshot(store.state)]
