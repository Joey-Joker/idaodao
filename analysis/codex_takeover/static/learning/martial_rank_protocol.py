"""Original ordinary self-learning codecs only; no router, eligibility or upgrade grant."""
import struct
from skill_protocol import request_body,response

REQUEST=0x10CD
NOTIFY=0x10D1
GUARDS={
    'UI_next_definition_id':(0x34635C2,'418b9514010000e852375801'),
    'UI_self_variant_and_id':(0x34635E2,'c745a7010000008945ab'),
    'UI_native_size_and_opcode':(0x34635FC,'41b9140000004c8d45a7bacd100000e840bb8efe'),
    'next_rank':(0x49E6D51,'0fb64028ffc0448bc0'),
    'same_level_group_lookup':(0x49E6D5F,'8b5008488b4c2440e814000000'),
    'request_encode_type':(0x3B07B1A,'8b11498bcbe87c06deff'),
    'request_encode_self_spell':(0x3B079DF,'4883fa0175418b11498bc8e8b107deff'),
    'request_decode_self_spell':(0x3B07B64,'4883f801751c488bd1498bcae85b08deff'),
    'notify_decode_actor_and_spell':(0x3B08090,'4883ec284c8bca488bd1498bc9e88e03deff85c075104883c208498bc94883c428e91a03deff'),
    'notify_actor_label':(0x3B080D2,'4c8d0d5f70ca01'),
    'notify_spell_label':(0x3B0810A,'4c8d0d1f63cb01'),
}


def decode_self_upgrade(inner,actor):
    if type(actor)is not int or not 0<actor<2**64:raise ValueError('Exact actor required')
    if len(inner)<28 or int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('Foreign original upgrade actor')
    body=request_body(REQUEST,inner)
    if len(body)!=8:raise ValueError('Original self learning wire is8B, not native20B union storage')
    mode,spell=struct.unpack('>II',body)
    if mode!=1 or not 0<spell<2**31:raise ValueError('Only original self variant and exact next FullSkill ID supported')
    return dict(learn_type=mode,next_fullskill_id=spell)


def build_learn_notify(actor,new_fullskill_id):
    if type(actor)is not int or not 0<actor<2**64 or type(new_fullskill_id)is not int or not 0<new_fullskill_id<2**31:
        raise ValueError('Exact original notification identity required')
    return response(NOTIFY,struct.pack('>QI',actor,new_fullskill_id))


def decode_learn_notify(packet):
    if len(packet)!=24 or struct.unpack_from('>III',packet)!=(24,NOTIFY,NOTIFY):raise ValueError('Original skill learn notification envelope')
    return struct.unpack_from('>QI',packet,12)
