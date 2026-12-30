"""Short-lived owned-script proof for the local3023 supply UI, no native calls."""
import hashlib,json,time,uuid,re

SHELVES=(2225,3623,3654,4022)
FIELDS=('actor','scene','map_id','npc','shop_id','revision','issued_at_ms','expires_at_ms',
        'notice_queued_verified','caption_verified','prepare_open')
POLICY='offline-original-silver-supplies3023-ui-v1'

class SupplyUIBridge:
    def __init__(self,terrain,*,clock=time.time):
        self.t=terrain;self.clock=clock;self.context=None;self.sender=None
        self.proof=None;self.sent={};self.last_wall_ms=0
    def _now(self):
        now=int(self.clock()*1000)
        if now<0:raise ValueError('local supply UI wall clock')
        return now
    def publish(self,scene,actor,map_id,npc,*,notice_queued,prepare_open=False):
        if notice_queued is not True:raise ValueError('local supply notice must be queued before UI authorization')
        if type(prepare_open)is not bool:raise ValueError('explicit local shop preparation scope')
        fields=self.t._context(scene,actor,map_id)
        if type(npc)is not int or not 0<npc<2**64 or (npc>>48)&15!=2:raise ValueError('original local NPC RID required')
        if (int(fields['actor'])>>48)&15!=1:raise ValueError('original player RID required')
        scope=dict(fields,npc=str(npc),shop_id=3023,prepare_open=prepare_open)
        now=self._now()
        with self.t.context_send_lock:
            with self.t.lock:
                if now<self.last_wall_ms:
                    self.context=None;self.proof=None;self.sent.clear();return False
                self.last_wall_ms=now
                if self.t.context!=fields or self.t.sender is None:return False
                sender=self.t.sender
                if self.sender is not sender or self.context is None or any(self.context[k]!=v for k,v in scope.items()):
                    revision=hashlib.sha256(json.dumps(dict(scope,policy=POLICY,nonce=uuid.uuid4().hex),sort_keys=True).encode()).hexdigest()
                    self.proof=None;self.sent.clear()
                else:revision=self.context['revision']
                payload=dict(scope,revision=revision,issued_at_ms=now,expires_at_ms=now+2000,
                             notice_queued_verified=True,caption_verified=False)
                self.context=payload;self.sender=sender
                self.sent={key:value for key,value in self.sent.items() if value['expires_at_ms']>now}
                self.sent[(revision,now)]=dict(payload)
                while len(self.sent)>8:self.sent.pop(next(iter(self.sent)))
            try:sender(dict(type='identity_supply_ui_context',payload=dict(payload)))
            except Exception:
                with self.t.lock:self.context=None;self.proof=None;self.sent.clear()
                return False
        return True
    def receive(self,payload):
        required={*FIELDS,'kind','ok','shelf_ids','live_screen_verified'}
        if type(payload)is not dict or not required<=set(payload) or set(payload)-required-{'reason'}:return False
        if 'reason'in payload and(type(payload['reason'])is not str or len(payload['reason'])>512):return False
        if payload['kind']!='identity_supply_ui_result' or type(payload['ok'])is not bool or payload['live_screen_verified']is not False:return False
        if type(payload['revision'])is not str or re.fullmatch('[a-f0-9]{64}',payload['revision'])is None:return False
        if payload['shelf_ids']!=list(SHELVES) or any(type(v)is not int for v in payload['shelf_ids']):return False
        now=self._now()
        with self.t.lock:
            current=self.context
            if current is None or self.sender is not self.t.sender:return False
            if self.t.context!={k:current[k] for k in ('scene','actor','map_id')}:return False
            if type(payload['issued_at_ms'])is not int or type(payload['expires_at_ms'])is not int:return False
            original=self.sent.get((payload['revision'],payload['issued_at_ms']))
            if original is None or any(payload[k]!=original[k] or type(payload[k])is not type(original[k]) for k in FIELDS):return False
            if now<self.last_wall_ms or not original['issued_at_ms']-250<=now<original['expires_at_ms']:return False
            self.proof=dict(payload) if payload['ok'] else None
            return True
    def ready(self,scene,actor,map_id,npc):
        now=self._now()
        with self.t.lock:
            p=self.proof;c=self.context
            return bool(p and c and self.sender is self.t.sender and now>=self.last_wall_ms and
                        p['issued_at_ms']-250<=now<p['expires_at_ms'] and
                        self.t.context==dict(scene=scene,actor=str(actor),map_id=map_id) and
                        all(c[k]==v for k,v in dict(scene=scene,actor=str(actor),map_id=map_id,npc=str(npc),shop_id=3023).items()) and
                        p['revision']==c['revision'])
    def revoke(self):
        with self.t.context_send_lock:
            with self.t.lock:
                had=self.context is not None;sender=self.t.sender
                self.context=None;self.proof=None;self.sent.clear();self.sender=None
            if had and sender is not None:
                try:sender(dict(type='identity_supply_ui_context',payload=None))
                except Exception:pass
