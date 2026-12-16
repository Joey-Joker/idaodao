"""Review-only transaction adapters; not imported by running production."""
import copy
from static.combat.wudu_chuanfeng_hit_candidate import propose_hit,attest_initial_scope,_runtime_scope

def entry_effect(e,root,state,context,plan,packets):
    receipt=context.get('_chuanfeng_phase_receipt')
    if not plan or not receipt:return
    proposed,extra,meta=propose_hit(e,root,plan,context,state,receipt)
    if meta['triggered']:
        proposed['version']=state['version']+1;state.clear();state.update(proposed);packets.extend(extra)

def quote_owner(runtime,root,plans,receipt):
    e=getattr(runtime.c.active[0],'entry_skills',None)
    if e is None:return None
    scope=_runtime_scope(runtime,e);state=e.fresh_state(scope)
    powers=copy.deepcopy(runtime.c.active[1].bag.effect_handler.powers);powers.update(runtime.store.state.powers)
    context=dict(scope=scope,powers=powers,target_is_player=False)
    if e.scope is None and e.state is None:context['_chuanfeng_initial_scope_proof']=attest_initial_scope(runtime,e,context)
    packets=[];triggered=False;expected=state['version']
    for plan in plans:
        proposed,extra,meta=propose_hit(e,root,plan,context,state,receipt)
        if meta['triggered']:state=proposed;packets.extend(extra);triggered=True
    if not triggered:return None
    state['version']=expected+1
    return dict(owner=e,scope=scope,expected=expected,state=state,packets=packets)

def install_owner(runtime,proposal):
    if not proposal:return []
    e=proposal['owner'];scope=proposal['scope']
    if _runtime_scope(runtime,e)!=scope or e.fresh_state(scope)['version']!=proposal['expected']:
        raise ValueError('Chuanfeng owner ledger changed before installation')
    e.scope=scope;e.state=proposal['state'];return proposal['packets']
