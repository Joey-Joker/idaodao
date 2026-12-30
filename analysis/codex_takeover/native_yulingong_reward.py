"""震木奖励 NPC 领取及持久化物品投放。"""
from native_dungeon_runtime import actor_id
from native_system_chat import build_system_chat
from native_yulingong import wood_reward_open, wood_reward_row
from npc_protocol import (build_npc_leave, build_npc_leave_talk,
                          build_npc_talk_response, decode_npc_talk_request)
from yulingong_catalog import wood_event


def handle_talk(instances, inner):
    context = instances.context
    if (context is None or 'yulingong' not in context
            or context['phase'] != 'complete'):
        return None
    challenge = context['yulingong']
    wood = challenge.get('wood')
    if (wood is None or wood['phase'] != 'complete' or challenge['training']
            or wood_event(context['plane_id']) is None
            or not wood_reward_open(context, instances.mall.store.wall_clock())):
        return None

    request = decode_npc_talk_request(inner, instances.mall.actor)
    row = wood_reward_row(context)
    reward_actor = actor_id(context['id'], row['boss_id'])
    if request['npc'] != reward_actor:
        return None

    packets = [build_npc_talk_response(reward_actor, npc_type=1),
               build_npc_leave_talk(reward_actor), build_npc_leave(reward_actor)]
    claim = (context['id'], reward_actor)
    if claim not in instances.yulingong_reward_claimed:
        import copy,dungeon_journal
        from native_yulingong import random_reward_items
        store=instances.mall.store
        proposed=copy.deepcopy(store.state)
        reward_key,created=dungeon_journal.enqueue(proposed,
            f'yulingong:{context["id"]}:{challenge["node_id"]}',context['map_id'],
            challenge['node_id'],random_reward_items(context),now=int(store.wall_clock()))
        if created:store._commit(proposed)
        claimed=dungeon_journal.claim(store,only=reward_key)
        if claimed:
            instances.mall._restore()
            packets.extend(instances.mall.snapshot_packets())
            packets.append(build_system_chat('震木节点随机奖励已放入背包。',
                server_time=int(store.wall_clock())))
            instances.yulingong_reward_claimed.add(claim)
            instances.emit('yulingong_reward_interacted',actor=instances.mall.actor,
                instance=context['id'],node=challenge['node_id'],
                npc_template=row['template_id'],tier=wood['reward_tier'])
        elif reward_key in store.state.travel['dungeons']['delivered']:
            instances.yulingong_reward_claimed.add(claim)
        else:
            packets.append(build_system_chat(
                '背包空间不足，震木奖励已保存；腾出空间后会自动入包。',
                server_time=int(store.wall_clock())))
    return packets
