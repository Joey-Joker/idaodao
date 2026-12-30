"""Explicit online literal MP restoration; no offline credit or login grant.

Original fight83 is MP_RESTORE and fight87 MP_RESTORE_INTERVAL(ms). The
offline rule applies that integer literal per interval. Only the sole socket
owner commits, preserving all other Store resources and receipts.
"""
import copy,math
from native_power4 import _scope

POLICY='offline-original-mp-literal-per-interval-v1'

class ManaRestore:
    def __init__(self,store,effect,profile,active,blocked,emit,*,clock):
        self.store=store;self.effect=effect;self.profile=profile;self.active=active
        self.blocked=blocked;self.emit=emit;self.clock=clock;self.retry=0.;self.log_at=0.;self.reset()
    def reset(self):self.last=None;self.key=None;self.credit=0.;self.spec=None
    def poll(self):
        now=self.clock()
        if not isinstance(now,(int,float))or not math.isfinite(now):self.reset();return[]
        if now<self.retry:self.reset();return[]
        try:scope=_scope(self.active(),self.store.actor)
        except (ValueError,OSError):scope=None
        if scope is None or self.store.state.powers[0][0]<=0 or self.blocked(scope,now):self.reset();return[]
        fight=self.profile()['fight'];amount,interval=fight[83],fight[87]
        if type(amount)is not int or amount<0 or type(interval)is not int or not 1000<=interval<=20000:
            self.reset();return[]
        spec=(amount,interval);seconds=interval/1000
        if self.last is None or scope!=self.key or spec!=self.spec or not 0<=now-self.last<=2:
            self.credit=0.
        else:self.credit+=now-self.last
        self.last=now;self.key=scope;self.spec=spec
        count=int((self.credit+1e-9)/seconds);self.credit=max(0,self.credit-count*seconds)
        old=self.store.state.powers[1];cur,maximum=old;new=(min(maximum,cur+amount*count),maximum)
        if new==old:return[]
        from native_item_effects import build_power_sync
        packet=build_power_sync(self.store.actor,{1:new});proposed=copy.deepcopy(self.store.state);proposed.powers[1]=new
        try:self.store._commit(proposed)
        except OSError as error:
            self.reset();self.retry=now+2
            if now>=self.log_at:
                self.log_at=now+30
                try:self.emit('offline_mana_restore_io_failure',error=str(error)[:256])
                except OSError:pass
            return[]
        self.effect.powers[1]=new
        try:self.emit('offline_mana_restored',actor=self.store.actor,before=old,after=new,
                      amount_literal=amount,interval_ms=interval,policy=POLICY,original_server_tick_proven=False)
        except OSError:pass
        return[packet]
