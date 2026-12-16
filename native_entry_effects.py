"""Explicit offline support/resource effects, shared by private/public phases.

Only caller-owned copied ledgers change here. No write, packet dispatch,
timers or independent Buff/resource authority is established by this helper.
"""
from native_entry_skills import fields,healing,CONTROL

def apply(controller,profile,root,row,state,context,plan,packets,changes,*,now,phase):
    from native_career_cast_bridge import enabled
    described=enabled(controller,root)
    from native_wudu_chuanfeng import entry_effect
    entry_effect(controller,root,state,context,plan,packets)
    from native_roll_completion import ROLLS
    if root==row['id'] and root in ROLLS and phase['behavior'] in (11060,11061,11062,11063):
        # Current SkillBehaviorQG attacker DEFAULT BuffBehavior at leftTime 0.
        lifetime={0:1000,1:1165}.get(phase['strike_type'])
        if lifetime is not None:controller.add_buff(state,controller.actor,1059,lifetime,packets,at=now)
    if healing(row)and not(described and profile['id']in(7,13)):
        f=fields(row);fight=profile['fight'];attack=(fight[7]+fight[8]+fight[2]+fight[3])/2
        amount=max(1,int(abs(f['flat'])+abs(f['factor'])*max(0,attack)))
        from native_dungeon_healing import received
        amount=received(getattr(controller,'_dungeon_control_owner',None),amount)
        cur,maximum=changes.get(0,context['powers'][0]);changes[0]=(min(maximum,cur+amount),maximum)
    target=context.get('target')
    if not described and root in(20004001,11141034,11160301,13117001):state['status']['evade_until']=now+.8
    if not described and root==20009001 and target:
        state['status']['control_until']=now+2;state['status']['control_actor']=target
    if not described and root==11152001:state['status']['decoy_until']=now+5
    if not described and root==12119001 and row['id']==12119101:
        current,maximum=changes.get(9,context['powers'][9]);changes[9]=(min(maximum,current+maximum*3//10),maximum)
    if plan and plan['damage']:
        if profile['id']==3 and not described:
            for index in(9,10):
                current,maximum=changes.get(index,context['powers'][index]);changes[index]=(min(maximum,current+10),maximum)
        if not described and root in CONTROL and target and now>=state['status'].get('control_ready',0):
            controller.add_buff(state,target,1004,2000,packets,group=1004,category=10)
            state['status'].update(control_until=now+2,control_actor=target,control_ready=now+5)
    controller.apply_transition(profile,root,row,state,context,plan,packets,changes,now=now)
