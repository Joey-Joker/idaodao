"""Pure trap placements/outcomes with exact original cages and explicit local RNG.

Callers must supply a verified current AnimalTrapTable row keyed by the actual
trap item ID. Old3005..3012 name/order mapping is deliberately not accepted.
No target process, file writes, item grants or arbitrary Lua evaluation.
"""
import copy,hashlib,math
from cultivation_state import validate_json
from identity_catalog import IdentityCatalog
import identity_hunting_capture_catalog as catalog
import identity_hunting_protocol as wire

POLICY='offline-original-trap-single-attempt-independent-evade-v1'
MAX_RECEIPTS=4096

def initial_state():return dict(version=1,traps={},captures={},receipts={},cooldowns={})
def validate_state(state):
    validate_json(state)
    if type(state)is not dict or set(state)!=set(initial_state())or state['version']!=1:raise ValueError('capture state schema')
    if any(type(state[k])is not dict for k in('traps','captures','receipts','cooldowns'))or len(state['traps'])>5 or len(state['receipts'])>MAX_RECEIPTS or len(state['captures'])>MAX_RECEIPTS:raise ValueError('capture state bounds')
    if len(state['cooldowns'])>8 or any(not k.isdigit()or type(v)is not int or v<0 for k,v in state['cooldowns'].items()):raise ValueError('capture original item cooldown state')
    for key,row in state['traps'].items():
        if key!=row.get('id')or set(row)!={'id','rid','item_id','scope','position','physical_position','placed','expires','radius','definition'}:raise ValueError('capture trap schema')
        if type(row['placed'])is not int or type(row['expires'])is not int or not row['placed']<row['expires']:raise ValueError('capture trap expiry')
        if type(row['radius'])is not int or not 1<=row['radius']<=100000:raise ValueError('capture trap radius')
        for p in('position','physical_position'):
            if type(row[p])is not list or len(row[p])!=4 or any(type(v)is not int for v in row[p]):raise ValueError('capture trap native position')
    return copy.deepcopy(state)

def _scope(ctx):
    if type(ctx.get('actor'))is not int or ctx['actor']<=0 or type(ctx.get('map_id'))is not int or ctx['map_id']<=0 or type(ctx.get('scene'))is not str or not ctx['scene']:raise ValueError('capture owned scope')
    return dict(actor=ctx['actor'],map_id=ctx['map_id'],scene=ctx['scene'])

def _ready(ctx):
    scope=_scope(ctx)
    if ctx.get('dead')is not False or ctx.get('instance_id')!=0 or ctx.get('native_sample_verified')is not True:raise ValueError('capture public living native sample required')
    if not any(r['identity_id']==7 and r['identity_state']==2 for r in ctx['core']['identities']):raise ValueError('original trap requires hunter identity7')
    if type(ctx.get('level'))is not int or ctx['level']<31:raise ValueError('original trap actor minimum level')
    for p in('position','physical_position'):
        if type(ctx.get(p))is not list or len(ctx[p])!=4 or any(type(v)is not int for v in ctx[p]):raise ValueError('capture original native position required')
    return scope

def _rows(state):return [dict(rid=t['rid'],expires=t['expires'],position=t['position'],map_id=t['scope']['map_id'])for t in state['traps'].values()]
def _plan(before,after,*,packets=(),consumes=(),grants=(),captured=(),scope=''):
    return dict(expected_activity=validate_state(before),after=validate_state(after),response=list(packets),consumes=list(consumes),grants=list(grants),captured=list(captured),receipt_scope=scope,policy=POLICY,official_capture_formula_recovered=False)

def place(state,ctx,item,definition,now,*,token,policy):
    before=validate_state(state);after=copy.deepcopy(before);scope=_ready(ctx)
    if policy!=POLICY:raise ValueError('capture local probability policy not enabled')
    if type(now)is not int or now<0 or type(token)is not str or not 1<=len(token)<=128 or token in before['receipts']or token in before['traps']:raise ValueError('capture server token/time')
    resource=catalog.trap_item(item['template_id']);r=resource['raw']
    now_ms=ctx.get('now_ms',now*1000)
    if type(now_ms)is not int or now_ms//1000!=now or now_ms<before['cooldowns'].get(str(item['template_id']),0):raise ValueError('original trap item cooldown')
    if ctx['level']<r['min_level']or r['max_level']and ctx['level']>r['max_level']:raise ValueError('original trap item level')
    if item.get('container')!=2 or type(item.get('slot'))is not int or type(item.get('uid'))is not int or item['uid']<=0 or type(item.get('amount'))is not int or item['amount']<1:raise ValueError('capture actual normal inventory item')
    if type(definition)is not dict or definition.get('native_verified')is not True:raise ValueError('current original trap definition must be verified')
    if definition.get('dwAnimalTrapID')!=item['template_id']:
        approved=catalog.current_trap_definitions()['definitions'].get(item['template_id'])
        if not approved or definition!=approved:raise ValueError('current original trap item association not approved')
    attrs=IdentityCatalog().attributes(ctx['core']['identities']);maximum=min(5,2+attrs[27])
    if len(after['traps'])>=maximum:raise ValueError('original trap count base2+talent limit')
    # Every active trap belongs to this exact public scene. Caller reconciles
    # scene/expiry before placement; no ghost trap can consume a slot forever.
    if any(t['scope']!=scope or now>=t['expires']for t in after['traps'].values()):raise ValueError('capture reconcile required before placement')
    radius=int(definition['nEffectRange'])+attrs[5];duration=int(definition['nEffectTimeSec'])+attrs[9]
    if not 1<=radius<=100000 or not 1<=duration<=86400:raise ValueError('original trap duration/range bounds')
    rid=int.from_bytes(hashlib.sha256(('offline-capture:'+str(scope['actor'])+':'+token).encode()).digest()[:8],'big')or 1
    after['traps'][token]=dict(id=token,rid=rid,item_id=item['template_id'],scope=scope,position=list(ctx['position']),physical_position=list(ctx['physical_position']),
        placed=now,expires=now+duration,radius=radius,definition={k:int(definition.get(k,0))for k in('dwAnimalTrapID','nEffectTimeSec','nEffectRange','nCaptureRate1','nCaptureRate2','nCaptureRatePreyer','nCaptureRateReptile','nCaptureRateRare','nCaptureLvLowerLimit','nCaptureLvUpperLimit')})
    after['cooldowns'][str(item['template_id'])]=now_ms+int(r['cooldown'])
    consumed=dict(container=2,slot=item['slot'],uid=item['uid'],template_id=item['template_id'],expected_amount=item['amount'],expected_flags=item['flags'],amount=1)
    return _plan(before,after,packets=[wire.trap_sync(_rows(after))],consumes=[consumed],scope=token)

def _candidate(ctx,target,after):
    if(target.get('resource_verified')is not True or target.get('owner')!=ctx['actor']or target.get('map_id')!=ctx['map_id']or target.get('scene')!=ctx['scene']or target.get('alive')is not True):raise ValueError('capture owned live target required')
    definition=catalog.capture_animal(target['animal_id']);original=target.get('original_definition',{}).get('attributes',{})
    if original!=definition['original_definition']['attributes']or target.get('template_id')!=int(original['dwNpcID']):raise ValueError('capture original NPC identity mismatch')
    if type(target.get('rare'))is not bool:raise ValueError('capture explicit trusted rarity classification required')
    pos=target.get('position')
    if type(pos)is not list or len(pos)!=4 or any(type(v)is not int for v in pos):raise ValueError('capture current native target position')
    rid=target.get('rid');gen=target.get('generation')
    if type(rid)is not int or rid<=0 or type(gen)is not int or gen<1:raise ValueError('capture target generation')
    key=f'{rid}:{gen}'
    if key in after['captures']:raise ValueError('animal already captured')
    return definition,pos,key

def poll(state,ctx,targets,now,*,policy):
    before=validate_state(state);after=copy.deepcopy(before);scope=_ready(ctx)
    if policy!=POLICY:raise ValueError('capture local probability policy not enabled')
    if type(now)is not int or now<0:raise ValueError('capture server epoch seconds')
    attrs=IdentityCatalog().attributes(ctx['core']['identities'])
    packets=[];grants=[];captured=[];settled=[]
    for token,t in list(after['traps'].items()):
        if now<t['placed']:continue # Wall clock rollback never grants/restores.
        if t['scope']!=scope or now>=t['expires']:
            del after['traps'][token];after['receipts'][token]=dict(at=now,outcome='expired',animal='0');packets.append(wire.trap_timeout(t['rid']));settled.append(token);continue
        # Explicit local trigger interval: no instant placement success. Every
        # trap makes at most one attempt, at the first eligible native animal.
        if now<t['placed']+1:continue
        candidates=[]
        for target in targets:
            try:d,pos,key=_candidate(ctx,target,after)
            except(ValueError,KeyError):continue
            level=int(d['original_definition']['attributes']['nLevel']);r=t['definition']
            if not r['nCaptureLvLowerLimit']<=level<=r['nCaptureLvUpperLimit']or pos[3]!=t['physical_position'][3]:continue
            distance=sum((pos[i]-t['physical_position'][i])**2 for i in range(3))
            if distance<=t['radius']**2:candidates.append((distance,target,d,key))
        if not candidates:continue
        _,target,d,key=min(candidates,key=lambda c:(c[0],c[1]['rid']))
        mapping={'AT_RUNNING':('nCaptureRate1',6),'AT_FLYING':('nCaptureRate2',7),'AT_PREYER':('nCaptureRatePreyer',28),'AT_REPTILE':('nCaptureRateReptile',29)}
        category=d['original']['AnimalType']
        if category not in mapping:continue
        field,index=mapping[category];rate=t['definition'][field]+attrs[index]
        if target['rare']:rate+=t['definition']['nCaptureRateRare']+attrs[8]
        rate=max(0,min(100,rate));evade=int(d['original']['nDodgeTrapRate'])
        if not 0<=evade<=100:raise ValueError('original animal evasion probability')
        def roll(label):return int.from_bytes(hashlib.sha256((token+':'+key+':'+label).encode()).digest(),'big')%100
        success=roll('evade')>=evade and roll('capture')<rate
        if success:
            cage=catalog.cage(d['cage_id']);grants.append(dict(template_id=cage['template_id'],amount=1,flags=1))
            after['captures'][key]=dict(at=now,animal_id=d['animal_id'],cage_id=cage['template_id'],pet_id=cage['pet_id'],trap=token)
            captured.append(dict(rid=target['rid'],generation=target['generation'],animal_id=d['animal_id']))
        del after['traps'][token];after['receipts'][token]=dict(at=now,outcome='captured'if success else'failed',animal=str(target['rid']))
        packets.append(wire.trap_outcome(target['rid'],t['rid'],success=success));settled.append(token)
    if not settled:return None
    if len(after['receipts'])>MAX_RECEIPTS or len(after['captures'])>MAX_RECEIPTS:raise ValueError('capture receipt bound')
    packets.append(wire.trap_sync(_rows(after)))
    receipt=hashlib.sha256(':'.join(settled).encode()).hexdigest()[:32]
    return _plan(before,after,packets=packets,grants=grants,captured=captured,scope=receipt)

def revoke(state,now,*,reason='scope_closed'):
    before=validate_state(state);after=copy.deepcopy(before)
    if type(now)is not int or now<0 or type(reason)is not str:raise ValueError('capture revoke context')
    if not after['traps']:return None
    packets=[]
    for token,t in list(after['traps'].items()):
        after['receipts'][token]=dict(at=now,outcome='cancelled',animal='0');packets.append(wire.trap_timeout(t['rid']))
    after['traps']={};packets.append(wire.trap_sync([]))
    return _plan(before,after,packets=packets,scope=hashlib.sha256((reason+':'+':'.join(before['traps'])).encode()).hexdigest()[:32])
