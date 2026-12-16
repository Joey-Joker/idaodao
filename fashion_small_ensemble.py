"""谐韵小乐团的原动作与当前席位授权。"""
import hashlib
import json
from functools import lru_cache
from pathlib import Path

from fashion_skill_protocol import build_skill_change

ROOT = 20201119
LEAVE = 20201135
SEATS = {20201120: 401187, 20201136: 401203, 20201151: 401219, 20201166: 401235, 20201181: 401251}
PLAY = frozenset(range(20201120, 20201196)) - SEATS.keys() - {LEAVE}
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/fashion_small_ensemble_original.json'


@lru_cache(maxsize=1)
def source():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != 'cbf98f3b2057c74266f7243510a588f5f26c589a036eaf81dd95ce052ed8debd':
        raise ValueError('Original small ensemble records changed')
    return json.loads(raw)


def update_performance(performance, actor, state, now, packets):
    """原Persist临时动作随本次房间状态刷新，旁观者只同步状态包。"""
    definitions = source()['buffs']
    owned = tuple(row for row in state['buffs'][str(actor)].values()
                  if row.get('literal_book_anchor') == ROOT and row['until'] > now)
    actions = set()
    presentation = []
    for row in owned:
        grants = {int(op['arguments'][0]['value'])
                  for frame in definitions[str(row['id'])]['functions']['PersistFunc']['frames']
                  for op in frame['operations'] if op['operation_name'] == 'LearnSkill'}
        actions.update(grants)
        if row['native'] and (grants or row['id'] in SEATS.values()):
            presentation.append(bytes.fromhex(row['literal_native_add']))
    previous = set(performance['actions'])
    for forget, changes in ((True, previous - actions), (False, actions - previous)):
        packets.extend(build_skill_change(spell, forget=forget, source_type=1) for spell in sorted(changes))
    return dict(performance, actions=tuple(sorted(actions)),
                owner_buffs=tuple((row['id'], row['serial']) for row in owned),
                ensemble_buffs=tuple(presentation))
