"""Original voiced cues scoped to the active dungeon encounter."""
from functools import lru_cache
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / 'static/dungeons/battle_voice_catalog.json'


@lru_cache(maxsize=1)
def catalog():
    data = json.loads(PATH.read_bytes())
    if data['schema'] != 'original-dungeon-battle-voice-v1':
        raise ValueError('Unknown dungeon battle voice catalog')
    return data['encounters']


def attack(runtime, boss, skill, *, sequence=(), exact_only=False):
    from npc_terrain import TerrainBridge
    if not isinstance(runtime.terrain, TerrainBridge):
        return
    entry = catalog().get(f'{runtime.context["map_id"]}:{boss["row"]["boss_id"]}')
    if entry is None or entry['template'] != boss['row']['template_id']:
        return
    played = boss.setdefault('battle_voice_played', [])
    now = runtime.clock()
    if now < boss.get('battle_voice_next', 0):
        return
    phase = str(runtime._npc_phase())
    announced = boss.setdefault('battle_voice_phases', [])
    cue = entry['skills'].get(str(skill))
    if cue and cue['chat'] in played:
        cue = None
    if cue is None and not exact_only and phase not in announced:
        if phase == '0':
            cue = entry.get('opening')
            if cue is not None and cue.get('chat', cue.get('event')) in played:
                cue = None
        if cue is None and not any(
            (bound := entry['skills'].get(str(stage['skill_id']))) and bound['chat'] not in played
            for stage in sequence
        ):
            cue = next((candidate for candidate in entry.get('phases', {}).get(phase, ())
                        if candidate['chat'] not in played), None)
    if cue is None:
        return
    key = cue.get('chat', cue.get('event'))
    if runtime.terrain.play_boss_voice(runtime.scene, runtime.mall.actor, runtime.context['map_id'],
                                     boss['actor'], entry['template'], cue):
        played.append(key)
        if phase not in announced:
            announced.append(phase)
        boss['battle_voice_next'] = now+cue.get('delay_ms',0)/1000+6
