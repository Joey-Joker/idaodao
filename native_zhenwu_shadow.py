"""Initialize audited career cooperators after a real map movement sample."""
import hashlib
from native_puppet_protocol import PuppetState,build_puppet_sync
SOURCE_BEFORE_SHA256='22abdd7a5f405eb096b2b6029d6bf16b8b9a8a8b3fdf2911f0323eff76acf0cf'

# Original cooperatorType is config index + 1. These are presentation slots;
# Tangmen's slot 0 continues to be owned by its existing PuppetRuntime.
PRESENTATION_SLOTS={0:(0,1,3,4),4:(0,),7:(0,2,3),8:(0,1),9:(1,),13:(0,)}

def shadow_actor_id(owner,index=0):
    if type(owner) is not int or not 0<owner<2**64:raise ValueError('shadow owner')
    if index:
        local=hashlib.sha256(f'career-presentation:{owner}:{index}'.encode()).digest()[:6]
        return 0x1f000000000000|int.from_bytes(local,'big')
    return 0x1f000000000000|(owner&0xffffffffffff)

class CareerPuppet:
    def __init__(self,role,emit):
        self.owner=role['actor_id'];self.emit=emit;self.created=False;self.career=role['career']
        if self.career not in PRESENTATION_SLOTS:raise ValueError('unsupported puppet career')
        gender=int.from_bytes(bytes.fromhex(role['model'])[:4],'big')
        if gender not in (0,1,2):raise ValueError('unsupported shadow gender')
        # Original QSPuppetConfig groups each career's slots by owner gender.
        base,step={0:(10,5),4:(1,2),7:(25,5),8:(40,3),9:(49,4),13:(78,1)}[self.career]
        self.bindings=tuple((index,shadow_actor_id(self.owner,index),base+step*gender+index)
                            for index in PRESENTATION_SLOTS[self.career])
        _,self.actor,self.config=self.bindings[0]

    def reset(self):
        self.created=False

    def place(self,indices,position):
        if not self.created:raise ValueError('Presentation puppet not initialized in current scene')
        states=[PuppetState(actor,self.owner,config,2,0,index,*position)
                for index,actor,config in self.bindings if index in indices]
        if len(states)!=len(indices):raise ValueError('Presentation puppet slot unavailable')
        return build_puppet_sync(self.owner,states)

    def on_ground_sample(self,movement):
        if self.created or not movement.sampled:return []
        if movement.actor!=self.owner:raise ValueError('shadow sample owner')
        return self.initialize(movement.position)

    def initialize(self,position):
        if self.created:return []
        states=[PuppetState(actor,self.owner,config,2,0,index,*position)
                for index,actor,config in self.bindings]
        packet=build_puppet_sync(self.owner,states)
        packets=[packet]
        from native_career_puppet_owner import resource_catalog
        from native_buff_protocol import build_buff_add
        for state in states:
            buff=int(resource_catalog()['rows'][state.config]['m_nBuffID'])
            packets.append(build_buff_add(state.actor,buff,self.owner,0x53560000+state.index,0,run_forever=True))
        self.created=True
        self.emit('zhenwu_shadow_initialized' if self.career==0 else 'career_puppet_initialized',
                  owner=self.owner,puppet=self.actor,career=self.career,config=self.config,position=position,
                  bindings=[dict(index=s.index,actor=s.actor,config=s.config)for s in states])
        return packets

def cast_position(e,root,context,*,new_array=True,owner=None):
    if e.profile['id']!=0:return []
    from native_zhenwu_fusion import ROOTS as FUSION_ROOTS
    index={18102001:0,18106001:4,18109501:3,18112101:1}.get(root)
    if root in FUSION_ROOTS:
        if not new_array or 'presentation_puppets' not in context:return []
        cooperator=e.row(root)['selection']['cooperatorType']
        if cooperator!=5:raise ValueError('大驱影阵原始影子槽位变更')
        index=cooperator-1
    if index is None or root==18109501 and not new_array:return []
    shadow=(e._career_cast_owner if owner is None else owner).c.shadow
    if shadow.owner!=e.actor:raise ValueError('Presentation puppet owner changed')
    return [shadow.place((index,),context['wire_position'])]

class ZhenwuShadow(CareerPuppet):
    def __init__(self,role,emit):
        if role['career']!=0:raise ValueError('Zhenwu shadow career')
        super().__init__(role,emit)
