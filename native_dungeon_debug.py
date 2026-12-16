"""Explicit one-use user-authorized local defeat; not normal combat evidence."""
from pathlib import Path
import copy,hashlib,json,math,re,time
from native_dungeon_packets import build_unit_powers,build_unit_dead
from travel_state import receipt
import dungeon_journal

def defeat(runtime,command,*,wall_clock=time.time):
    r=runtime;ctx=r.context;b=r.boss
    if type(command)is not dict:raise ValueError('调试指令格式无效')
    if not r.active() or ctx['phase']!='active' or not b or b['hp'][0]<=0:raise ValueError('没有可调试击败的当前首领')
    if r._sample() is None or r.store.state.powers[0][0]<=0:raise ValueError('当前角色未就绪')
    if (command.get('instance')!=str(ctx['id']) or command.get('boss_actor')!=str(b['actor']) or
        type(command.get('boss_id'))is not int or command['boss_id']!=b['row']['boss_id']):raise ValueError('当前首领或话本已变化')
    if ('actor'in command and command['actor']!=str(r.mall.actor)) or ('scene'in command and command['scene']!=r.c.npcs.scene):
        raise ValueError('当前角色或场景已变化')
    if r.intros and r.intros.blocked(b['row']['boss_id']):raise ValueError('请等当前登场镜头结束')
    grant_id=command.get('grant_id')
    if type(grant_id)is not str or not re.fullmatch('[0-9a-f]{32}',grant_id):raise ValueError('需要明确的一次性调试授权')
    path=Path(r.store.path).parent/'dungeon_debug_authorizations.json'
    try:
        with path.open('rb') as stream:raw=stream.read(32769)
    except OSError as error:raise ValueError('没有本次调试授权') from error
    if len(raw)>32768:raise ValueError('调试授权格式无效')
    from native_inventory_store import no_duplicate_keys
    try:data=json.loads(raw,object_pairs_hook=no_duplicate_keys)
    except (ValueError,UnicodeError) as error:raise ValueError('调试授权格式无效') from error
    if type(data)is not dict or type(data.get('grants'))is not list or len(data['grants'])>128 or any(type(g)is not dict for g in data['grants']):
        raise ValueError('调试授权格式无效')
    grants=[g for g in data.get('grants',[]) if g.get('id')==grant_id]
    if data.get('schema')!='one-use-local-dungeon-defeat' or len(grants)!=1:raise ValueError('没有本次调试授权')
    grant=grants[0];now=wall_clock()
    if 'preview_next'in grant and type(grant['preview_next'])is not bool:raise ValueError('自动预览授权必须是明确的布尔值')
    if (type(now)not in(int,float) or not math.isfinite(now) or
        any(type(grant.get(k))is not int for k in ('actor','map_id','boss_id')) or
        grant['actor']!=r.mall.actor or grant['map_id']!=ctx['map_id'] or grant['boss_id']!=b['row']['boss_id'] or
        type(grant.get('expires'))not in (int,float) or not math.isfinite(grant['expires']) or
        not now<=grant['expires']<=now+3600):raise ValueError('调试授权已过期或不属于本角色/首领')
    if ('instance'in grant and (type(grant['instance'])is not int or grant['instance']!=ctx['id'])) or ('boss_actor'in grant and (type(grant['boss_actor'])is not int or grant['boss_actor']!=b['actor'])):
        raise ValueError('调试授权不属于本次话本或首领')
    token=hashlib.sha256(('user-requested-preview-defeat:'+grant_id).encode()).hexdigest()
    durable_key='dungeon-debug.'+grant_id
    if token in r.store.state.travel['history'] or durable_key in r.store.state.gm_history:raise ValueError('本次调试授权已使用')
    if len(r.store.state.gm_history)>=4096:raise ValueError('一次性调试授权记录已满，不能丢弃旧回执')
    hp=(0,b['hp'][1]);packets=[build_unit_powers(b['actor'],hp=hp),build_unit_dead(b['actor'],timestamp=int(now))]
    proposed=copy.deepcopy(r.store.state);proposed_ctx=proposed.travel['instance']
    if proposed_ctx['hp'].get(str(b['actor']))!=list(b['hp']):raise ValueError('首领血量已变化，请重试')
    proposed_ctx['hp'][str(b['actor'])]=list(hp);proposed_ctx['dead'].append(b['actor'])
    final=r._final_boss()
    if final:proposed_ctx['phase']='complete'
    loot=r.reward_provider(ctx['map_id'],b['row']['boss_id'],r.rng)
    if not dungeon_journal.death(proposed,r.instance,ctx['map_id'],b['row']['boss_id'],loot,
                                 boss_template_id=b['row']['template_id'],final=final,
                                 started_at=ctx['created'],now=now):
        raise ValueError('当前首领已有击败记录')
    receipt(proposed.travel,token,'complete')
    # Travel history intentionally evicts old navigation receipts at256. Keep
    # the one-use user grant in the existing non-evicting GM journal too, in
    # the SAME HP/reward commit. Do not mark the separate grant file consumed.
    proposed.gm_history[durable_key]=dict(command=dict(action='one-use-local-dungeon-defeat',grant_id=grant_id,
        actor=r.mall.actor,instance=ctx['id'],map_id=ctx['map_id'],boss_id=b['row']['boss_id'],boss_actor=b['actor'],
        preview_next=grant.get('preview_next',False)),
        result=dict(completed=True,normal_combat_validation=False,timestamp=int(now)))
    r._commit(proposed);b['hp']=hp;b['aggro']=False;r.next_stage=r.clock()+3
    packets.extend(r._clear_casts())
    upcoming=r.rows[r.index+1] if not final else None
    message='已按本次请求调试击败'+b['row']['name']+'。'
    if upcoming:
        p=upcoming['position'];message+='下一位：'+upcoming['name']+f'，约（{round(p["x"]/100)}，{round(p["y"]/100)}）。'
    else:message+='本次话本已结束。'
    packets.extend(r._notice(message))
    r.emit('dungeon_user_requested_debug_defeat',instance=r.instance,map_id=ctx['map_id'],boss_id=b['row']['boss_id'],
        npc_actor=b['actor'],grant_id=grant_id,normal_combat_validation=False)
    if upcoming and grant.get('preview_next') is True:
        # The defeat/grant/reward is already committed. A failed convenience
        # move must never discard its death feedback or make the grant reusable.
        try:
            from native_dungeon_preview_position import approach_next
            followup=approach_next(r)
            if type(followup)not in(list,tuple) or any(type(p)is not bytes or len(p)<12 for p in followup):
                raise ValueError('Invalid bounded next-Boss preview feedback')
            packets.extend(followup)
        except Exception as error:
            packets.extend(r._notice('本次首领已击败；自动前往下一位未完成，请按提示手动靠近。'))
            r.emit('dungeon_debug_preview_position_failed',instance=r.instance,map_id=ctx['map_id'],
                boss_id=b['row']['boss_id'],grant_id=grant_id,reason=str(error)[:256])
    return packets
