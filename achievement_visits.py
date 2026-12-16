"""Original public NPC points referenced by identity-visit achievements."""
from functools import cache
import json
import math
from pathlib import Path

from achievement_catalog import event_requirements

HIDE_CONDITIONS = {
    'return qs.IsQuestAccepted(2040)': ('accepted', 2040),
    'return qs.IsQuestCommitted(23824)': ('committed', 23824),
}


@cache
def worlds():
    source = Path(__file__).with_name('static') / 'achievements/npc_visits.json'
    data = json.loads(source.read_bytes())
    requirements = event_requirements()[31]
    targets = {row['iAchvReqParam1'] for row in requirements}
    if (data['schema'] != 'original-achievement-npc-visits-v1'
            or set(map(int, data['definitions'])) != targets
            or data['missing_definitions'] or data['unplaced']):
        raise ValueError('Original identity-visit NPC resource is incomplete')

    worlds = {}
    for map_id, original in data['maps'].items():
        mid = int(map_id)
        points = []
        definitions = {}
        seen = set()
        for source_point in original['points']:
            template = int(source_point['NPCID'])
            instance = int(source_point['InstanceID'])
            if template not in targets or int(source_point['MapID']) != mid or instance in seen:
                raise ValueError('Original identity-visit point identity changed')
            seen.add(instance)
            attributes = data['definitions'][str(template)]['attributes']
            npc_type = attributes['enumNpcType']
            kind = {'ET_NPC': 1, 'ET_NORMAL': 2}[npc_type]
            definition = data['definitions'][str(template)]['definition']
            if definition['type'] is None:
                if npc_type != 'ET_NORMAL':
                    raise ValueError('Original identity-visit NPC type is unresolved')
                definition_type = kind
            else:
                definition_type = definition['type']
            normalized = dict(id=template, name=attributes['szName'], type=definition_type,
                              level=definition['level'], avatar_id=definition['avatar_id'],
                              selectable=definition['selectable'],
                              hide_condition=definition['hide_condition'])
            definitions[str(template)] = normalized
            point = dict(instance_id=instance, template_id=template,
                         position=dict(x=int(source_point['PosX']), y=int(source_point['PosY'])))
            condition = normalized['hide_condition']
            if condition:
                kind, quest_id = HIDE_CONDITIONS[condition]
                point[f'hide_if_quest_{kind}'] = quest_id
            points.append(point)
        worlds[mid] = (dict(map_id=mid, npcs=points, definitions=definitions), dict(npcs={}))

    return worlds


def merge(existing):
    from static.dungeons.build_all_entry_world import merge_world_catalog
    return merge_world_catalog(existing, worlds())
