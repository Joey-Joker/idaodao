"""快捷任务的原场景入口；私有上下文与普通剧情进度分别持有。"""
from hashlib import sha256
from story_places import NI_MANOR, ZHUXIAN_TOWN

SCENES = {9020: (11103, NI_MANOR), 19807: (11511, ZHUXIAN_TOWN)}


def supported(qid, args):
    return qid in SCENES and args == [SCENES[qid][1].plane, 0, 0]


def owner(context):
    from native_story_quick_effects import transfer_token
    if context is not None:
        for qid, (mid, scene) in SCENES.items():
            token = transfer_token(qid, 'accept', 0)
            if (context['map_id'], context['plane_id'], context['session']) == (mid, scene.plane, 'story-quick:' + token):
                return qid
    return None


def enter(story, head, args):
    from native_travel_catalog import tables, transfer_location
    qid, token = head['quest'], head['token']
    if not supported(qid, args):
        raise ValueError('快捷剧情原场景入口未恢复')
    c = story.quick.c
    state = story.quick.mall.store.state
    if state.travel['instance'] is not None or not c.instances.gameplay or state.powers[0][0] <= 0:
        return []
    mid, scene = SCENES[qid]
    target = transfer_location(tables()[1][scene.entrance])
    if target['map_id'] != mid:
        raise ValueError('快捷剧情入口原落点与原副本地图不符')
    identity = sha256(f'story-quick-plane:{story.quick.mall.actor}:{token}'.encode()).digest()
    context = dict(id=int.from_bytes(identity[:8], 'big') or 1, plane_id=scene.plane, map_id=mid,
        origin=c.travel.current_location(), location=target, created=int(story.quick.mall.store.wall_clock()),
        phase='loading', session='story-quick:' + token, hp={}, dead=[], casts=[])
    return c.travel.change_instance(target, context, token, retry_refunded=True)


def return_completed(story):
    from native_story_quick import completed_ids
    state = story.quick.mall.store.state
    if owner(state.travel['instance']) == 9020 and 9020 in completed_ids(state.story_quick):
        token = sha256(b'story-quick:9020:scene-return').hexdigest()
        return story.quick.c.instances._leave(bytes.fromhex(token), token=token)
    return []
