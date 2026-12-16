"""Pure original reset costs and explicit shared paid-credit refund policy.

No save/transport mutation. Ledger credit is actual talent-exp paid, never list
price. Linked survivors retain a credit; the last surviving alias refunds once.
Original XML omitted cooldown uses an explicitly approved local zero policy.
"""
from copy import deepcopy
from functools import lru_cache
import hashlib,json
from cultivation_state import validate_json
from identity_catalog import IdentityCatalog,identity_id
from identity_core import validate_core,_already_linked
import identity_protocol as wire

POLICY='offline-identity-shared-paid-credit-v1'
COOLDOWN_POLICY='xml-missing-reset-cooldown-zero-v1'
MAX_CREDITS=8192
I32_MAX=2**31-1

def _n(v,name,lo=0,hi=I32_MAX):
    if type(v)is not int or not lo<=v<=hi:raise ValueError('identity reset invalid '+name)
    return v
def _key(node):return ':'.join(map(str,node))
def _node(key):
    if type(key)is not str:raise ValueError('identity credit node')
    p=key.split(':')
    if len(p)!=3 or any(not v.isascii()or not v.isdecimal()or str(int(v))!=v for v in p):raise ValueError('identity credit node')
    return tuple(map(int,p))
def _selected(core):return {r['identity_id']:r for r in core['identities']if r['identity_state']==2}
def _nodes(core):
    return {(r['identity_id'],t['talent_id'],lv)for r in _selected(core).values()for t in r['talents']for lv in range(1,t['talent_level']+1)}
def fingerprint(core):
    body={k:deepcopy(core[k])for k in('reset_times','identities')}
    return hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':')).encode()).hexdigest()
@lru_cache(maxsize=1)
def _catalog():return IdentityCatalog()

def _components(c):
    graph={k:set()for k in c.talents}
    for key,row in c.talents.items():
        for i in range(1,8):
            name=row.get('enLinkIdentity'+str(i)+'Type','IDENTITY_TYPE_NONE');tid=int(row.get('iLinkTalent'+str(i)+'ID',0))
            if name=='IDENTITY_TYPE_NONE'or not tid:continue
            other=(identity_id(name),tid,key[2])
            if other not in graph:raise ValueError('original shared identity rank missing')
            graph[key].add(other);graph[other].add(key)
    result={}
    for key in graph:
        if key in result:continue
        seen={key};pending=[key]
        while pending:
            for other in graph[pending.pop()]-seen:seen.add(other);pending.append(other)
        group=sorted(_key(k)for k in seen)
        for k in seen:result[k]=group
    return result

@lru_cache(maxsize=1)
def _default_components(c):
    return tuple((key,tuple(group))for key,group in _components(c).items())

def components(catalog=None):
    if catalog is not None:return _components(catalog)
    return {key:list(group)for key,group in _default_components(_catalog())}

def _credit_id(receipt,node):return hashlib.sha256((receipt+'\0'+_key(node)).encode()).hexdigest()
def _blank(core,origin):return dict(version=1,policy=POLICY,fingerprint=fingerprint(core),credits={},migration=origin)
def validate_ledger(ledger,core,catalog=None):
    c=catalog or _catalog();validate_core(core,c);validate_json(ledger)
    if(type(ledger)is not dict or set(ledger)!={'version','policy','fingerprint','credits','migration'}or type(ledger['version'])is not int or ledger['version']!=1
        or ledger['policy']!=POLICY or ledger['fingerprint']!=fingerprint(core)or type(ledger['credits'])is not dict
        or len(ledger['credits'])>MAX_CREDITS or type(ledger['migration'])is not str):raise ValueError('identity credit ledger schema/stale core')
    groups=components(catalog);holders=_selected(core);owned=_nodes(core);totals={iid:0 for iid in holders}
    for key,r in ledger['credits'].items():
        if(type(key)is not str or len(key)!=64 or type(r)is not dict
            or set(r)!={'amount','holder','node','members','status','receipt'}or r['status']not in('active','refunded')
            or type(r['receipt'])is not str or not 1<=len(r['receipt'])<=200):raise ValueError('identity credit record schema')
        _n(r['amount'],'credit amount',1);_n(r['holder'],'credit holder',0,255)
        if r['node']:
            node=_node(r['node'])
            if key!=_credit_id(r['receipt'],node):raise ValueError('identity credit source receipt key')
            if node not in groups or r['members']!=groups[node]:raise ValueError('identity credit original shared component')
            if r['status']=='active'and not any(n in owned and n[0]==r['holder']for n in map(_node,r['members'])):
                raise ValueError('identity credit holder has no learned alias')
        elif r['members']!=[]:raise ValueError('unattributed legacy identity credit')
        if r['status']=='active':
            if r['holder']not in holders:raise ValueError('identity credit holder missing')
            totals[r['holder']]+=r['amount']
        elif r['holder']!=0:raise ValueError('refunded identity credit has holder')
    if any(totals[iid]!=r['consume_exp']for iid,r in holders.items()):raise ValueError('identity credit paid totals mismatch')
    return deepcopy(ledger)

def _add_paid(ledger,before,after,command,receipt,actual,c):
    if type(receipt)is not str or not 1<=len(receipt)<=160:raise ValueError('identity credit source receipt')
    iid=command['identity_id'];old=_nodes(before);new=_nodes(after);added=sorted(new-old)
    if old-new or any(n[0]!=iid for n in added)or not added:raise ValueError('identity learn credit progression mismatch')
    if command['action']=='learn'and added!=[(iid,command['talent_id'],command['talent_level'])]:raise ValueError('identity learn credit node mismatch')
    if command['action']not in('learn','one_click_upgrade'):raise ValueError('identity credit learn action')
    records=_selected(after);groups=components(c);total=0
    for node in added:
        row=c.talent(*node);amount=0 if _already_linked(before,row,node[2])else c.talent_cost(row,records[iid]['identity_index'])['talent_exp']
        _n(amount,'original paid cost');total+=amount
        if not amount:continue
        key=_credit_id(receipt,node)
        if key in ledger['credits']:raise ValueError('identity credit repeated source receipt')
        ledger['credits'][key]=dict(amount=amount,holder=iid,node=_key(node),members=groups[node],status='active',receipt=receipt)
    if total!=actual:raise ValueError('identity credit actual cost differs from original linked rule')
    expected={k:r['consume_exp']for k,r in _selected(before).items()}
    actual_totals={k:r['consume_exp']for k,r in _selected(after).items()}
    if actual_totals.get(iid,0)-expected.get(iid,0)!=total or any(actual_totals.get(k,0)!=v for k,v in expected.items()if k!=iid):
        raise ValueError('identity credit source consume-exp delta')
    ledger['fingerprint']=fingerprint(after);return ledger

def migrate(core,history=None,catalog=None):
    """Recover only monotonic, complete original C3C learn receipts.

    Unknown old per-node attribution becomes an explicit aggregate credit. Such
    a credit can reset safely only when no learned shared survivor remains.
    """
    c=catalog or _catalog();validate_core(core,c);history=history or{}
    if type(history)is not dict:raise ValueError('identity history map')
    baseline=deepcopy(core)
    for r in baseline['identities']:
        r.update(level=0,consume_exp=0,talents=[])
    ledger=_blank(baseline,'complete-original-C3C-receipts');snapshots=[]
    try:
        if core['reset_times']:raise ValueError('pre-ledger reset history cannot prove source')
        for receipt,event in history.items():
            if event.get('operation')not in('core_learn','core_one_click_upgrade'):continue
            packets=[bytes.fromhex(p)for p in event.get('response',[])];full=[p for p in packets if len(p)>=12 and int.from_bytes(p[4:8],'big')==0xc3c]
            if len(full)!=1:raise ValueError('learn receipt missing unique original C3C')
            snap=wire.decode_snapshot(full[0]);validate_core(snap,c)
            if snap['reset_times']!=core['reset_times']or not _nodes(snap)<=_nodes(core):raise ValueError('nonmonotonic legacy learn history')
            snapshots.append((len(_nodes(snap)),receipt,event['command'],snap))
        current=baseline
        for _,receipt,command,snap in sorted(snapshots,key=lambda r:(r[0],r[1])):
            if _nodes(snap)==_nodes(current):
                if any(r['consume_exp']!=_selected(current).get(iid,{}).get('consume_exp',0)for iid,r in _selected(snap).items()):raise ValueError('inconsistent duplicate learn snapshot')
                continue
            iid=command['identity_id'];before=_selected(current).get(iid,{}).get('consume_exp',0);after=_selected(snap).get(iid,{}).get('consume_exp',0)
            _add_paid(ledger,current,snap,command,receipt,after-before,c);current=snap
        if _nodes(current)!=_nodes(core)or any(_selected(current).get(iid,{}).get('consume_exp',0)!=r['consume_exp']for iid,r in _selected(core).items()):
            raise ValueError('incomplete legacy learned-node history')
        ledger['fingerprint']=fingerprint(core);return validate_ledger(ledger,core,c)
    except (ValueError,KeyError,TypeError):
        ledger=_blank(core,'legacy-aggregate-unattributed-refuse-shared-refund')
        for iid,r in _selected(core).items():
            if r['consume_exp']:
                key=hashlib.sha256(f'legacy:{fingerprint(core)}:{iid}'.encode()).hexdigest()
                ledger['credits'][key]=dict(amount=r['consume_exp'],holder=iid,node='',members=[],status='active',receipt='legacy-aggregate')
        return validate_ledger(ledger,core,c)

def append_learning(ledger,before,after,command,*,actual_talent_exp,receipt,history=None,catalog=None):
    c=catalog or _catalog();validate_core(before,c);validate_core(after,c)
    value=validate_ledger(ledger,before,c)if ledger else migrate(before,history,c)
    value=_add_paid(value,before,after,command,receipt,_n(actual_talent_exp,'actual talent-exp'),c)
    return validate_ledger(value,after,c)

def rebind_unchanged(ledger,before,after,*,history=None,catalog=None):
    """Choose/unlock changes identity slots without creating paid credits."""
    c=catalog or _catalog();value=validate_ledger(ledger,before,c)if ledger else migrate(before,history,c)
    if _nodes(before)!=_nodes(after):raise ValueError('identity credit unexpected node removal/addition')
    value['fingerprint']=fingerprint(after);return validate_ledger(value,after,c)

def reset_cost(core,now,*,catalog=None,cooldown_policy=None,cooldown_seconds=None):
    c=catalog or _catalog();_n(now,'server time');cost=c.reset_cost(core['reset_times'])
    ordinal=cost['ordinal'];row=next(r for r in c.reset if int(r['nStartTimes'])<=ordinal and (int(r['nEndTimes'])==-1 or ordinal<=int(r['nEndTimes'])))
    if cooldown_seconds is not None:cd=_n(cooldown_seconds,'verified native cooldown');origin='verified-native-current-row'
    elif 'nColdDownTime'in row:cd=_n(int(row['nColdDownTime']),'original cooldown');origin='original-explicit-XML'
    elif cooldown_policy==COOLDOWN_POLICY:cd=0;origin=COOLDOWN_POLICY
    else:raise ValueError('original reset cooldown omitted; explicit offline policy required')
    if core['last_reset_time']+cd>now:raise ValueError('original identity reset cooldown active')
    currency={'MONEY_BANGYIN':'bound_silver','MONEY_YINLIANG':'silver'}.get(cost['money_type'])
    if currency is None:raise ValueError('unknown original reset currency')
    return dict(costs={currency:cost['money']},template_costs=cost['items'],metadata=dict(ordinal=ordinal,cooldown_seconds=cd,cooldown_source=origin))

def quote_reset(core,ledger,command,now,*,history=None,catalog=None,stalled=False,cooldown_policy=None,cooldown_seconds=None):
    c=catalog or _catalog();validate_core(core,c);_n(now,'server time')
    if command.get('action')!='cancel':raise ValueError('identity reset command')
    if stalled:raise ValueError('摆摊时无法重置身份')
    iid=command['identity_id'];record=_selected(core).get(iid)
    if record is None:raise ValueError('identity reset not selected')
    if any(r.get('identity_id')==iid for kind in('train','auto_learn')for r in core[kind]):raise ValueError('original identity training/automatic refund not recovered')
    value=validate_ledger(ledger,core,c)if ledger else migrate(core,history,c);after=deepcopy(core);groups=components(c)
    owned=_nodes(core);removed={n for n in owned if n[0]==iid};surviving=owned-removed
    if any(r['status']=='active'and r['holder']==iid and not r['node']for r in value['credits'].values()):
        if any(any(_node(k)in surviving for k in groups[n])for n in removed):
            raise ValueError('旧档共享付费天赋来源不明确，不能安全退款；需要完整学习收据')
    refund=0;transfers=[]
    for key,r in value['credits'].items():
        if r['status']!='active'or r['holder']!=iid:continue
        aliases=sorted(_node(k)for k in r['members']if _node(k)in surviving)
        if aliases:
            new_holder=aliases[0][0];r['holder']=new_holder;transfers.append(dict(credit=key,to_identity=new_holder,amount=r['amount']))
        else:r.update(holder=0,status='refunded');refund+=r['amount']
    exp=after['talent_exp']
    if exp['exp']+refund>exp['max_exp']or exp['exp']+refund>I32_MAX:raise ValueError('历练退款超出原上限，整单未执行')
    if refund>exp['cost_exp']:raise ValueError('identity paid refund exceeds original spent total')
    exp['exp']+=refund;exp['cost_exp']-=refund
    for r in after['identities']:
        if r['identity_id']==iid:r.update(identity_id=0,identity_state=1,level=0,consume_exp=0,talents=[])
        elif r['identity_state']==2:r['consume_exp']=sum(cr['amount']for cr in value['credits'].values()if cr['status']=='active'and cr['holder']==r['identity_id'])
    cost=reset_cost(core,now,catalog=c,cooldown_policy=cooldown_policy,cooldown_seconds=cooldown_seconds)
    after['reset_times']+=1;after['last_reset_time']=now;value['fingerprint']=fingerprint(after)
    validate_core(after,c);validate_ledger(value,after,c)
    return dict(progress=after,ledger=value,costs=cost['costs'],template_costs=cost['template_costs'],refund_exp=refund,transfers=transfers,
        packets=[wire.cancel(),wire.initial(**after),wire.attributes(c.attributes(after['identities']))],
        metadata=dict(policy=POLICY,**cost['metadata'],refunds_money=False,refunds_items=False,
            permanent_entitlements_preserved=True,activity_history_preserved=True,ledger_migration=value['migration']))

def craft_levels(core,catalog=None):
    """Original un-gated twenty level1 skills plus remaining talent sources."""
    c=catalog or _catalog();from identity_crafting import initial_state
    result={int(k):r['level']for k,r in initial_state()['skills'].items()}
    for record in _selected(core).values():
        for n in record['talents']:
            for e in c.effects(c.talent(record['identity_id'],n['talent_id'],n['talent_level'])):
                if e['type']=='ITE_LEARN_CRAFT_SKILL'and e['param1']:result[e['param1']]=max(result.get(e['param1'],0),e['param2'])
    return result

def reconcile_crafting(craft,core,catalog=None):
    """Lower only qualification levels; retain recipes/exp/proficiency/receipts."""
    from identity_crafting import validate_crafting
    out=deepcopy(craft);levels=craft_levels(core,catalog)
    for key,row in out['skills'].items():
        if int(key)not in levels:raise ValueError('craft skill has no original base/source after reset')
        row['level']=levels[int(key)]
    validate_crafting(out);return out
