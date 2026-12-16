"""Verified original instance entries and side-effect-free offline entry quotes.

This module only reads bounded, hash-checked resources. It never writes saves,
charges money, creates actors, awards loot, or asserts an encounter is playable.
See static/dungeons/INSTANCE_CATALOG_API.txt for coordinator requirements.
"""
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
import copy
import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET

RESOURCE_ROOT = Path(__file__).resolve().parent / 'static' / 'dungeons'
SUPPORTED_PLANES = (504342, 504306, 504307, 501398, 501399)
# Hashes identify the original extracted XML, before XlsProp normalization.
SOURCES = {
    'planes': ('Data.Table.Plane.PlaneTable.PlaneTable_HB_1014288876.xml',
               'a120f225fede5f0173fbabfbd80dffc48c3006d7f362c2d465cfb40c934190d0', 1014288876),
    'conditions': ('Data.Table.Instance.InstanceCondCheck_HB_1033138428.xml',
                   'da94a13369b7b0264fa03470eb7b3838134886e250fa873cd737c77e93710d35', 1033138428),
    'transfers': ('Data.Table.TransferTable_91935823.xml',
                  '00501f41842c3dc4a5d857a24086aeece75f328bef6336e64834992b04aaef09', 91935823),
    'npc_functions': ('jiangnan_entry_functions.json',
                      '443783a940d7edf28ea8dc50cb97845a1a2ff82a69c2f6a7cf33d9ad233bbd3b', None),
}


def _integer(value, label, minimum=0, maximum=0x7fffffff):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError('Invalid ' + label)
    return value


def _xml_rows(raw, key):
    # Native XML uses [XlsProp], which is not an XML attribute name. Remove
    # exactly this export annotation; do not repair gameplay attributes.
    text = re.sub(r'\s+\[XlsProp\]="[^"]*"', '', raw.decode('utf-8-sig'))
    out = {}
    for node in ET.fromstring(text).iter():
        if key not in node.attrib:
            continue
        index = int(node.attrib[key])
        if index in out:
            raise ValueError('Duplicate original ' + key)
        if len(node):
            raise ValueError('Unexpected nested entry resource')
        out[index] = dict(node.attrib)
    return out


class InstanceCatalog:
    """Resolve audited entries; all returned objects are detached copies."""
    def __init__(self, root=RESOURCE_ROOT):
        self.root = Path(root)
        raw = {}
        self._sources = {}
        for name, (filename, digest, offset) in SOURCES.items():
            value = (self.root / filename).read_bytes()
            if hashlib.sha256(value).hexdigest() != digest:
                raise ValueError('Instance resource hash mismatch: ' + filename)
            raw[name] = value
            self._sources[name] = dict(file=filename, sha256=digest, source_offset=offset)
        planes = _xml_rows(raw['planes'], 'dwPlaneId')
        checks = _xml_rows(raw['conditions'], 'ID')
        transfers = _xml_rows(raw['transfers'], 'TransferId')
        self._entries = {}
        for pid in SUPPORTED_PLANES:
            plane = planes[pid]
            mid = int(plane['dwMapId'])
            destinations = [r for r in transfers.values() if int(r['MapId']) == mid]
            if len(destinations) != 1:
                raise ValueError('Missing or ambiguous original instance transfer')
            transfer = destinations[0]
            check_id = int(plane.get('dwEnterCheckIndex', 0))
            if check_id not in checks:
                raise ValueError('Missing original instance check')
            attr = checks[check_id]
            conditions = []
            for key, value in attr.items():
                match = re.fullmatch(r'Cond(\d+)Type', key)
                if match:
                    slot = match[1]
                    params = {k.removeprefix('Cond' + slot): v for k, v in attr.items()
                              if k.startswith('Cond' + slot + 'Param')}
                    conditions.append(dict(slot=int(slot), type=value, params=params))
            conditions.sort(key=lambda c: c['slot'])
            self._entries[pid] = dict(
                plane_id=pid, map_id=mid, normal_map_id=int(plane['dwNormalMapId']),
                name=plane['Designer_Remark'], plane_type=plane['dwPlaneType'],
                huaben_mode=int(plane['iHuabenMode']),
                original_max_players=int(plane.get('nSystemPlaneMaxPlayer', 1)),
                transfer_id=int(transfer['TransferId']),
                location=dict(map_id=mid, x=int(transfer['PosX']), y=int(transfer['PosY']),
                              z=int(transfer['PosZ']) if 'PosZ' in transfer else None,
                              layer=int(transfer.get('Layer', 0)),
                              direction=math.radians(float(transfer.get('Direction', 0)))),
                location_provenance=dict(source_has_z='PosZ' in transfer,
                    source_has_layer='Layer' in transfer, source_has_direction='Direction' in transfer,
                    missing_height='native_terrain_required',
                    absent_layer_policy='local_ground_layer_zero',
                    absent_direction_policy='local_zero_radians'),
                enter_check_id=check_id, conditions=conditions,
                limit=dict(type=plane['enEnterLimitType'], count=int(plane.get('nLimitCount', 0))),
                raw_plane=copy.deepcopy(plane), raw_enter_check=copy.deepcopy(attr),
                raw_transfer=copy.deepcopy(transfer),
                sources={k: copy.deepcopy(v) for k, v in self._sources.items() if k != 'npc_functions'})
        if len({e['map_id'] for e in self._entries.values()}) != len(self._entries):
            raise ValueError('Ambiguous instance map')
        self._functions = json.loads(raw['npc_functions'])

    def resolve_plane(self, plane_id):
        _integer(plane_id, 'plane ID', 1)
        if plane_id not in self._entries:
            raise ValueError('Unaudited instance plane')
        return copy.deepcopy(self._entries[plane_id])

    def resolve_map(self, map_id):
        _integer(map_id, 'map ID', 1)
        matches = [e for e in self._entries.values() if e['map_id'] == map_id]
        if len(matches) != 1:
            raise ValueError('Unaudited or ambiguous instance map')
        return copy.deepcopy(matches[0])

    def resolve_npc_leaf(self, npc_template, function_id):
        _integer(npc_template, 'NPC template', 1)
        _integer(function_id, 'NPC function ID', 1)
        npc = self._functions['npcs'].get(str(npc_template))
        node = npc and npc['nodes'].get(str(function_id))
        if not node:
            raise ValueError('Unknown original NPC entry leaf')
        tree = node['tree']; attrs = tree['attributes']; arrays = tree['arrays']
        if int(attrs['iFunc_type']) != 153 or any(arrays['child_idx']):
            raise ValueError('NPC function is not an instance-entry leaf')
        params = arrays['func_params']
        target = self.resolve_map(params[0])
        # The map/plane relationship is known. The meaning of numeric NPC
        # condition37 is not. A mapping must not masquerade as authorization.
        conditions = copy.deepcopy(node['legacy_function']['arrays'])
        reasons = list(node.get('reasons', []))
        if any(params[1:]):
            reasons.append('unrecovered_entry_variant_parameters')
        return dict(npc_template=npc_template, function_id=function_id,
                    map_id=target['map_id'], plane_id=target['plane_id'],
                    function_type=153, function_params=copy.deepcopy(params),
                    path=copy.deepcopy(node['path']), conditions=conditions,
                    supported=not reasons, blockers=reasons,
                    native_function_capture_verified=False,
                    source=copy.deepcopy(self._sources['npc_functions']))

    def quote_entry(self, role, plane_id, party_mode='solo'):
        """Return an eligibility plan; no reservations or state mutation.

        role needs positive actor_id and level. Limited entries additionally
        need instance_entries[plane_id] = authoritative current-period count.
        This quotes a direct plane request; it does NOT authorize an NPC leaf.
        """
        if not isinstance(role, Mapping):
            raise ValueError('Role mapping required')
        actor = _integer(role.get('actor_id'), 'actor ID', 1, 2**64-1)
        level = _integer(role.get('level'), 'role level', 1)
        entry = self.resolve_plane(plane_id)
        blockers = []; overrides = []; requirements = []
        shared=party_mode=='shared_longshou'and plane_id==504306 and entry['map_id']==10906 and entry['plane_type']=='E_PLANETYPE_TEAM'
        if shared:requirements.append('actual_shared_longshou_membership')
        elif party_mode != 'solo':
            blockers.append(dict(code='unsupported_party_mode', value=party_mode))
        elif entry['plane_type'] in ('E_PLANETYPE_TEAM', 'E_PLANETYPE_RAID'):
            overrides.append(dict(code='offline_one_actor_party',
                                  authorization='user_explicit_solo_team_and_raid',
                                  original_plane_type=entry['plane_type'],
                                  original_max_players=entry['original_max_players']))
        elif entry['plane_type'] != 'E_PLANETYPE_SINGLE':
            blockers.append(dict(code='unknown_plane_type', value=entry['plane_type']))
        for cond in entry['conditions']:
            kind = cond['type']; params = cond['params']
            if kind == 'E_ICT_LEVEL' and set(params) == {'Param1'}:
                minimum = int(params['Param1'])
                if minimum <= 0:
                    blockers.append(dict(code='unknown_level_condition', condition=cond))
                elif level < minimum:
                    blockers.append(dict(code='level_too_low', required=minimum, actual=level))
            elif kind in ('E_ICT_TEAM', 'E_ICT_RAID') and party_mode == 'solo':
                overrides.append(dict(code='offline_one_actor_condition', condition=copy.deepcopy(cond),
                                      authorization='user_explicit_solo_team_and_raid'))
            else:
                blockers.append(dict(code='unknown_instance_condition', condition=copy.deepcopy(cond)))
        limit = entry['limit']; used = None
        if limit['type'] == 'E_PELT_NONE':
            if limit['count'] != 0:
                blockers.append(dict(code='inconsistent_original_limit', limit=limit))
        elif limit['type'] == 'E_PELT_WEEKLY' and limit['count'] > 0:
            counts = role.get('instance_entries', {})
            if not isinstance(counts, Mapping):
                raise ValueError('Current-period instance entry counts must be a mapping')
            used = counts.get(plane_id, counts.get(str(plane_id)))
            if used is None:
                blockers.append(dict(code='missing_current_period_entry_count', plane_id=plane_id))
                requirements.append('authoritative_current_week_entry_count')
            else:
                _integer(used, 'current-period entry count')
                if used >= limit['count']:
                    blockers.append(dict(code='entry_limit_reached', used=used, maximum=limit['count']))
        else:
            blockers.append(dict(code='unknown_entry_limit', limit=limit))
        if entry['location']['z'] is None:
            requirements.append('native_terrain_height_before_scene_commit')
        requirements.append('remember_exact_origin_for_return')
        return dict(schema='tianya-local-instance-entry-quote', version=1,
                    allowed=not blockers, actor_id=actor, plane_id=plane_id,
                    map_id=entry['map_id'], party_mode=party_mode,
                    location=copy.deepcopy(entry['location']), entry=entry,
                    blockers=blockers, policy_overrides=overrides,
                    limit=dict(**limit, used=used, reservation_delta=1 if used is not None else 0),
                    requirements=requirements, npc_leaf_authorized=False,
                    cost_status='no_cost_field_in_recovered_entry_resources',
                    encounter_status='not_implied_by_entry_quote', rewards_status='not_restored')

    def quote_npc_entry(self, role, npc_template, function_id, party_mode='solo'):
        """Resolve original graph and fail closed on every unrecovered NPC check."""
        binding = self.resolve_npc_leaf(npc_template, function_id)
        plan = self.quote_entry(role, binding['plane_id'], party_mode)
        plan['npc_binding'] = binding
        plan['blockers'].extend(dict(code='npc_leaf_condition_unrecovered', reason=r)
                                for r in binding['blockers'])
        plan['allowed'] = not plan['blockers']
        plan['npc_leaf_authorized'] = binding['supported']
        return plan


@lru_cache(maxsize=1)
def _catalog():
    return InstanceCatalog()


def resolve_plane(plane_id):
    return _catalog().resolve_plane(plane_id)


def resolve_map(map_id):
    return _catalog().resolve_map(map_id)


def resolve_npc_leaf(npc_template, function_id):
    return _catalog().resolve_npc_leaf(npc_template, function_id)


def quote_entry(role, plane_id, party_mode='solo'):
    return _catalog().quote_entry(role, plane_id, party_mode)


def quote_npc_entry(role, npc_template, function_id, party_mode='solo'):
    return _catalog().quote_npc_entry(role, npc_template, function_id, party_mode)
