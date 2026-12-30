"""Explicit offline support/resource effects, shared by private/public phases.

Only caller-owned copied ledgers change here. No write, packet dispatch,
timers or independent Buff/resource authority is established by this helper.
"""
from native_entry_skills import fields,healing,CONTROL

def apply(controller,profile,root,row,state,context,plan,packets,changes,*,now):
    from static.combat.chuanfeng_owner_candidate import entry_effect
    entry_effect(controller,root,state,context,plan,packets)
    if healing(row):
        f=fields(row);fight=profile['fight'];attack=(fight[7]+fight[8]+fight[2]+fight[3])/2
        amount=max(1,int(abs(f['flat'])+abs(f['factor'])*max(0,attack)))
        cur,maximum=changes.get(0,context['powers'][0]);changes[0]=(min(maximum,cur+amount),maximum)
    target=context.get('target')
    if root in(20004001,11141034,11160301,13117001):state['status']['evade_until']=now+.8
    if root==20009001 and target:
        state['status']['control_until']=now+2;state['status']['control_actor']=target
    if root==11152001:state['status']['decoy_until']=now+5
    if root==12119001 and row['id']==12119101:
        current,maximum=changes.get(9,context['powers'][9]);changes[9]=(min(maximum,current+maximum*3//10),maximum)
    if plan and plan['damage']:
        if profile['id']==3:
            for index in(9,10):
                current,maximum=changes.get(index,context['powers'][index]);changes[index]=(min(maximum,current+10),maximum)
        if root in CONTROL and target and now>=state['status'].get('control_ready',0):
            controller.add_buff(state,target,1004,2000,packets,group=1004,category=10)
            state['status'].update(control_until=now+2,control_actor=target,control_ready=now+5)
    controller.apply_transition(profile,root,row,state,context,plan,packets,changes,now=now)
