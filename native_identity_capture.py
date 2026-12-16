"""Owned ordinary animal-trap adapter. Disabled without verified current rows.

No process access. Parent supplies the shared bounded hunting encounter, actual
AnimalTrapTable rows and an explicit rarity provider; there is no client-success
entry that grants a cage. Cage opening/PET learning remains a separate protocol.
"""
import copy,math,uuid
from native_items import NormalItem,decode_use,build_used,build_result
from native_purchase_store import PurchaseError
from cooldown_protocol import CooldownRow,build_cooldown_instance
import identity_hunting_capture as rules

ORDINARY_POOL_POLICY='offline-original-pq-normal85-cage-chain-pool-v1'

def approved_ordinary_provider(target):
    """Approved local pool, deliberately not recovered rare classification."""
    try:d=rules.catalog.capture_animal(target['animal_id'])
    except(KeyError,ValueError):return None
    from identity_hunting_pet_catalog import is_ordinary_animal
    if not is_ordinary_animal(d['original']):return None
    if target.get('template_id')!=int(d['original_definition']['attributes']['dwNpcID'])or target.get('original_definition')!=d['original_definition']:return None
    return False

def create_native_capture(host,hunting,*,rarity_provider=approved_ordinary_provider,include_original_capture_points=True):
    """Approved current rows and explicit ordinary-only nearby original points.

    Existing hunting registry remains the sole owner, capped at8 nearby actors.
    Parent enables this factory; it does not open processes or mutate a save.
    """
    if include_original_capture_points:
        import identity_hunting_resources
        from types import SimpleNamespace
        hunting.resources=SimpleNamespace(map_points=lambda mid:identity_hunting_resources.map_points(mid,include_capture=True))
    definitions=rules.catalog.current_trap_definitions()['definitions']
    return NativeCapture(host,hunting,definitions=copy.deepcopy(definitions),rarity_provider=rarity_provider,policy=rules.POLICY)

class NativeCapture:
    def __init__(self,host,hunting,*,definitions=None,rarity_provider=None,policy=None):
        self.h=host;self.c=host.c;self.hunting=hunting;self.definitions=definitions or{};self.rarity_provider=rarity_provider;self.policy=policy
        self.next_poll=0
        for key in self.state['captures']:hunting.suppressed.add(int(key.split(':')[0]))
    @property
    def state(self):return rules.validate_state(self.h.state['activities'].get('capture',rules.initial_state()))
    def _context(self):
        sample=self.hunting._sample();physical=[*map(math.trunc,sample['physical_position']),sample['position'][3]]
        return dict(actor=self.h.mall.actor,scene=self.c.npcs.scene,map_id=self.c.travel.location['map_id'],instance_id=sample['hunting_instance'],dead=False,
            native_sample_verified=True,level=self.h.role['level'],core=self.h.state['core'],position=list(sample['position']),physical_position=physical,now_ms=int(self.h.clock()*1000))
    def _identity(self,value):
        new=copy.deepcopy(self.h.state);new['activities']['capture']=rules.validate_state(value);return new
    def _commit(self,q,operation,command,inner,extra=()):
        if self.state!=q['expected_activity']:raise ValueError('stale capture quote')
        out=self.h._commit(operation,command,inner,self.h._plan(self._identity(q['after']),consumes=q['consumes'],grants=q['grants'],response=[*q['response'],*extra]))
        # Publish scene changes only after the same cage/material/receipt commit.
        for captured in q['captured']:out+=self.hunting.suppress_captured(captured['rid'])
        self.h.emit('identity_capture_committed',operation=operation,policy=rules.POLICY,official_capture_formula_recovered=False,
            cages=[g['template_id']for g in q['grants']])
        return out
    def handle_request(self,mid,inner):
        if mid!=0x3e80 or len(inner)<29 or inner[28]not in(3,7,8):return None
        req=decode_use(inner)
        if int.from_bytes(inner[16:24],'big')!=self.h.mall.actor:return []
        command=dict(req,target=req['target'].hex())
        # A committed placement still replays after its last trap item is gone.
        try:previous=self.h.tx.previous('capture_place',command,inner)
        except PurchaseError as error:
            self.h.emit('identity_capture_rejected',reason=str(error));return []
        if previous is not None:return [*previous,*self.h.mall.snapshot_packets()]
        item=next((i for i in self.h.mall.store.state.items if(i.container,i.position)==(req['container'],req['position'])),None)
        if type(item)is not NormalItem:return None
        try:resource=rules.catalog.trap_item(item.template_id)
        except ValueError:return None
        try:
            if self.policy!=rules.POLICY or self.rarity_provider is None:raise ValueError('capture local policy/current resources not enabled')
            self.h._ready()
            if req['action']!=3 or req['batch']not in(0,1)or req['slots']or req['amounts']or req['reward']or req['target_type']!=0:raise ValueError('ordinary single self-position trap use required')
            ctx=self._context();state=self.state
            # Only parent-verified current exact keys are accepted; this cannot
            # silently map an old table's3005 entry to30102001 by its name.
            definition=self.definitions.get(item.template_id)
            if definition is None:raise ValueError('current exact original trap definition unavailable')
            q=rules.place(state,ctx,dict(container=item.container,slot=item.position,uid=item.guid,template_id=item.template_id,amount=item.count,flags=item.flags),
                definition,int(self.h.clock()),token=uuid.uuid4().hex,policy=self.policy)
            cd=int(resource['raw']['cooldown'])
            extra=[build_used(item.template_id,1,item.flags&1),build_result(3,0,item.template_id,req['callback']),build_cooldown_instance([CooldownRow(2,item.template_id,cd,cd)])]
            out=self._commit(q,'capture_place',command,inner,extra)
            return out
        except ValueError as error:
            self.h.emit('identity_capture_rejected',template_id=item.template_id,reason=str(error));return []
    def poll_replies(self):
        now=int(self.h.clock())
        if now<self.next_poll or not self.state['traps']:return []
        self.next_poll=now+1
        try:ctx=self._context()
        except ValueError:return self.close()
        if self.policy!=rules.POLICY or self.rarity_provider is None:return []
        targets=[];life=self.hunting.state['animals']
        for target in self.hunting.targets():
            target['rare']=self.rarity_provider(copy.deepcopy(target));row=life.get(str(target['rid'])+':'+str(target['generation']))
            target['alive']=not row or not row['dead'];targets.append(target)
        q=rules.poll(self.state,ctx,targets,now,policy=self.policy)
        if q is None:return []
        operation='capture_'+q['receipt_scope']+'_settle'
        return self._commit(q,operation,dict(action='settle',scope=q['receipt_scope']),q['receipt_scope'].encode())
    def close(self):
        q=rules.revoke(self.state,int(self.h.clock()))
        if q is None:return []
        try:return self._commit(q,'capture_'+q['receipt_scope']+'_cancel',dict(action='cancel',scope=q['receipt_scope']),q['receipt_scope'].encode())
        except PurchaseError as error:
            if str(error)!='角色存档已在其他会话更新，请重新登录。':raise
            return []
