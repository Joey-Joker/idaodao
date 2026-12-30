"""Original normal-item subtype17 stPet_pro payload, no item/store mutation.

392A8B0 case17 ->38EE870 encode;392A9E0 case17 ->38EE8B0 decode.
Two u64 actor IDs then signed32 purity. Actor/actor for a self breeding event
is an explicit offline provenance policy, not established original semantics.
"""
import struct

SUBTYPE = 17
SIZE = 20
FIELDS = {'invitor_actor', 'acceptor_actor', 'purity_value'}


def cage(template_id):
    from identity_pet_cage_catalog import cage as lookup
    return lookup(template_id)


def validate_item(template_id, extension):
    """Exact original cage join plus proved minimum, never an invented max."""
    from identity_hunting_pet_catalog import row
    definition = cage(template_id)
    result = validate(extension)
    minimum = int(row(definition['pet_id'])['original']['iPurityMin'])
    if result['purity_value'] < minimum:
        raise ValueError('original cage pet purity minimum')
    return result


def validate(extension):
    if type(extension) is not dict or set(extension) != FIELDS:
        raise ValueError('original stPet_pro exact fields')
    for key in ('invitor_actor', 'acceptor_actor'):
        value = extension[key]
        if type(value) is not int or not 0 <= value < 2**64:
            raise ValueError('original stPet_pro actor U64')
    value = extension['purity_value']
    if type(value) is not int or not -(2**31) <= value < 2**31:
        raise ValueError('original stPet_pro purity I32')
    return dict(extension)


def encode(extension):
    value = validate(extension)
    return struct.pack('>QQi', value['invitor_actor'], value['acceptor_actor'], value['purity_value'])


def decode(data):
    if type(data) is not bytes or len(data) != SIZE:
        raise ValueError('original stPet_pro exact20 bytes')
    invitor, acceptor, purity = struct.unpack('>QQi', data)
    return validate(dict(invitor_actor=invitor, acceptor_actor=acceptor, purity_value=purity))
