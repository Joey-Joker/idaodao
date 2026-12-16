"""用户已确认的离线洞见规则：原合法池均匀抽取，可重复，解锁等级必出。

原版概率未恢复；服务端nonce与原请求生成32字节种子，重放由同Store回执去重。
"""
import random

POLICY='offline-canpian-uniform-original-pools-v1'
AUTHORIZATION='用户：全部接受，按上述离线规则补齐'


class Draw:
    def __init__(self,server_seed):
        if type(server_seed)is not bytes or len(server_seed)!=32:raise ValueError('洞见离线规则需要32字节服务端种子')
        self.rng=random.Random(int.from_bytes(server_seed,'big'));self.events=[]

    def __call__(self,kind,template_id,position,pool):
        ticket=self.rng.randrange(len(pool));selected=pool[ticket]
        self.events.append(dict(kind=kind,template_id=template_id,position=position,pool=list(pool),
            ticket=ticket,selected=selected,probability_denominator=len(pool)))
        return selected


def metadata(draw):
    return dict(offline_probability_policy=POLICY,random_events=draw.events,
        original_probability_recovered=False,production_activation_authorized=True)
