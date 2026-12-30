"""Adapt the owned asynchronous region/clock bridge to Atlas' sampled context."""
import time


class AtlasContextProvider:
    def __init__(self,terrain,*,clock=time.monotonic):
        self.bridge=terrain.enable_identity_context();self.pending={};self.scope=None
        self.clock=clock;self.next_sample=0
    def prime(self,scene,actor,map_id):
        scope=(scene,actor,map_id)
        if self.scope!=scope:
            self.close();self.scope=scope
            # Arms narrow UI scope before the creation button is clicked. No
            # reward, condition result or area is inferred from this request.
            self.next_sample=0
        token=self.pending.get(None)
        sample=self.bridge.take(token)if token else None
        if sample is not None:self.pending.pop(None,None)
        now=self.clock()
        if None not in self.pending and now>=self.next_sample:
            token=self.bridge.request(scene,actor,map_id)
            if token:self.pending[None]=token
            self.next_sample=now+1
        return sample
    def __call__(self,scope):
        self.prime(scope['scene'],scope['actor'],scope['map_id'])
        atlas_id=scope['atlas_id'];token=self.pending.get(atlas_id)
        if token:
            value=self.bridge.take(token)
            if value is None:return None
            self.pending.pop(atlas_id,None)
            if value['ok']:
                return dict(actor=int(value['actor']),scene=value['scene'],map_id=value['map_id'],
                    region_id=value['region_id'],sample_position=value['sampled_position'],
                    sample_at=value['sampled_at'],game_hour=value['game_hour'],
                    condition_definitions={r['id']:r for r in value['condition_definitions']})
        token=self.bridge.request(scope['scene'],scope['actor'],scope['map_id'],atlas_id=atlas_id)
        if token:self.pending[atlas_id]=token
        return None
    def close(self):
        if self.scope is not None:self.bridge.revoke()
        self.pending.clear();self.scope=None
