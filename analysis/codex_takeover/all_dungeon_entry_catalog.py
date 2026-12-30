"""Read-only all-dungeon entry index. Candidates are not admission decisions.

Build from retained original tables, preserving gates and NPC ancestors. This
module never changes a role, creates a plane, deducts fees, or sends packets.
The production five-map catalog is deliberately independent.
"""
from pathlib import Path
from collections import defaultdict, Counter
import copy, hashlib, json, re, sys, uuid

HERE = Path(__file__).resolve().parent
DATA = HERE / 'static/dungeons'
SCHEMA = 'tianya-all-original-dungeon-entry-catalog'
OUTPUT = DATA / 'all_entry_catalog.json'


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def build():
    sys.path.insert(0, str(DATA))
    sys.path.insert(0, str(HERE / 'static/npc'))
    from extract_single_longshoushan import xml
    from extract_npc_function_graph import build as npc_graph
    sources = {}

    def source(path, offset=None):
        raw = path.read_bytes()
        key = path.relative_to(HERE).as_posix()
        value = dict(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
        if offset is not None:
            value['tablebin_offset'] = offset
        sources[key] = value
        return key

    resource_file = DATA / 'resource_tables.json'
    source(resource_file)
    tables = _read(resource_file)
    indexed = defaultdict(list)
    table_sources = {}
    for table in tables:
        cls = table['source']['table_class']
        if cls not in ('PlaneTable', 'TransferTable', 'InstanceCondCheck', 'MapUiInstNewTable'):
            continue
        desc = table['source']
        path = DATA / desc['file']
        ref = source(path, desc['offset'])
        if sources[ref]['sha256'] != desc['sha256']:
            raise ValueError('Original resource hash mismatch: ' + ref)
        table_sources[desc['file']] = ref
        for row in table['rows']:
            indexed[cls].append(dict(attributes=row['attributes'], source=ref))

    planes = [r for r in indexed['PlaneTable'] if 'dwPlaneId' in r['attributes']]
    hb = [r for r in planes if 'PlaneTable_HB_' in r['source']]
    ui_by_map = defaultdict(list)
    ui_snapshots = []
    for offset in (1647156802, 1694186436):
        path = DATA / ('original_huaben_ui_' + str(offset) + '.xml')
        ref = source(path, offset)
        rows = [dict(e.attrib) for e in xml(path.read_bytes()).iter('m_Items') if e.get('iMapId')]
        ui_snapshots.append(dict(source=ref, rows=len(rows), unique_maps=len({r['iMapId'] for r in rows})))
        for row in rows:
            ui_by_map[int(row['iMapId'])].append(dict(attributes=row, source=ref))
    scope = {int(r['attributes']['dwMapId']) for r in hb} | set(ui_by_map)
    conditions = defaultdict(list)
    for r in indexed['InstanceCondCheck']:
        if 'ID' in r['attributes']:
            conditions[int(r['attributes']['ID'])].append(r)
    logic_by_map = defaultdict(list)
    for path in sorted((DATA / 'event_chain').glob('GenericSceneMapCfg_*.xml')):
        offset = int(path.stem.rsplit('_', 1)[1])
        ref = source(path, offset)
        for node in xml(path.read_bytes()).findall('generic_sc_map'):
            values = {c.tag: (c.text or '').strip() for c in node}
            mid = int(values['map_id'])
            if mid in scope:
                logic_by_map[mid].append(dict(logic_id=int(values['logic_id']), attributes=values, source=ref))

    names = ('NpcFuncEntryTable', 'NpcFuncConfigTable', 'NpcFuncTreeCfgTable', 'NpcFuncCondTable', 'NpcFuncListTable')
    nt = []
    for name in names:
        path = HERE / 'static/npc' / (name + '.json')
        data = _read(path)
        source(path, data['source_offset'])
        raw_path = path.with_suffix('.xml')
        ref = source(raw_path, data['source_offset'])
        if sources[ref]['sha256'] != data['source_sha256']:
            raise ValueError('NPC resource hash mismatch: ' + name)
        nt.append(data)
    actions = [r for r in nt[2]['rows'] if r['attributes'].get('iFunc_type') in ('131', '153')]
    templates = sorted({int(r['attributes']['iEntryID']) for r in actions})
    graphs = npc_graph(templates, *nt)
    tree_nodes = {}; npc_conditions = {}; template_rows = {}; routes = []
    for template in templates:
        graph = graphs[str(template)]
        template_rows[str(template)] = {k: copy.deepcopy(graph[k]) for k in ('template_id', 'entry', 'config', 'root_ids', 'unconditional_roots', 'over_protocol_function_limit')}
        for action in actions:
            if int(action['attributes']['iEntryID']) != template:
                continue
            node = graph['nodes'].get(str(action['id']))
            if node is None:
                raise ValueError('Unreachable original dungeon NPC action ' + str(action['id']))
            path = node['path']
            condition_ids = []
            for fid in path:
                tree = graph['nodes'][str(fid)]['tree']
                tree_nodes[str(fid)] = copy.deepcopy(tree)
                condition_ids.extend(c for c in tree['arrays'].get('cond_idx_lst', []) if c)
            for cid in set(condition_ids):
                npc_conditions[str(cid)] = copy.deepcopy(graph['conditions'].get(str(cid)))
            params = action['arrays'].get('func_params', [])
            target = params[0] if params else None
            direct_maps = [m for m in scope if m == target]
            plane_matches = [dict(map_id=int(p['attributes']['dwMapId']), plane_id=int(p['attributes']['dwPlaneId'])) for p in planes if int(p['attributes']['dwPlaneId']) == target]
            gaps = list(node['reasons'])
            if not direct_maps:
                gaps.append('parameter0_is_not_a_catalog_map; plane_id_matches_are_evidence_only')
            if len(params) != 4 or any(params[1:]):
                gaps.append('additional_function_parameters_not_interpreted')
            routes.append(dict(npc_template_id=template, function_id=action['id'], function_type=int(action['attributes']['iFunc_type']),
                root_id=path[0], path=path, parameters=params, target_map_matches=direct_maps,
                target_plane_matches=plane_matches, inherited_condition_ids=sorted(set(condition_ids)),
                request_opcode='0x151A' if action['attributes']['iFunc_type'] == '153' else None,
                action='native_NPC_function_request' if action['attributes']['iFunc_type'] == '153' else 'native_Huaben_UI_open_then_human_entry',
                gaps=sorted(set(gaps)), admission_status='requires_owned_NPC_context_and_independent_plane_gates'))

    def gates(identifier):
        if not identifier:
            return dict(id=0, candidates=[], status='no_explicit_condition_reference')
        candidates = copy.deepcopy(conditions[int(identifier)])
        return dict(id=int(identifier), candidates=candidates, status='unique_original_row' if len(candidates) == 1 else 'missing_or_ambiguous_original_row')

    entries = []
    used_condition_ids = set()
    for mid in sorted(scope):
        pp = [p for p in planes if int(p['attributes'].get('dwMapId', 0)) == mid]
        hh = [p for p in pp if 'PlaneTable_HB_' in p['source']]
        choices = hh or pp
        ui = ui_by_map[mid]
        tr = [r for r in indexed['TransferTable'] if int(r['attributes'].get('MapId', 0)) == mid and 'TransferId' in r['attributes']]
        descriptors = []
        for p in choices:
            a = p['attributes']
            active = gates(a.get('dwEnterCheckIndex'))
            passive = gates(a.get('dwPassiveEnterCheckIndex'))
            used_condition_ids.update(g['id'] for g in (active, passive) if g['id'])
            descriptors.append(dict(plane_id=int(a['dwPlaneId']), map_id=mid, normal_map_id=int(a.get('dwNormalMapId', 0)),
                plane_type=a.get('dwPlaneType'), mode=int(a.get('iHuabenMode', -1)), max_players=int(a.get('nSystemPlaneMaxPlayer', 0)),
                original=p, active_gate=active, passive_gate=passive,
                quota=dict(type=a.get('enEnterLimitType'), limit=int(a['nLimitCount']) if 'nLimitCount' in a else None,
                    status='original_reference_requires_owned_counter' if 'enEnterLimitType' in a else 'not_explicit_in_row')))
        event_ids = sorted({int(u['attributes']['iEventID']) for u in ui})
        logic_ids = sorted({r['logic_id'] for r in logic_by_map[mid]})
        navigation = []
        for u in ui:
            for path in re.findall(r'\[PathNpc,([^\]]+)\]', u['attributes'].get('szDesc', '')):
                navigation.append(dict(reference=path, ui_source=u['source'], npc_template_id=int(u['attributes'].get('iNpcID', 0))))
        transfer_candidates = []
        for t in tr:
            a = t['attributes']
            transfer_candidates.append(dict(transfer_id=int(a['TransferId']), original=t,
                position=dict(x=int(a['PosX']), y=int(a['PosY']), z=int(a['PosZ']) if 'PosZ' in a else None,
                    layer=int(a['Layer']) if 'Layer' in a else None, direction=int(a['Direction']) if 'Direction' in a else None),
                height_status='original_value' if 'PosZ' in a else 'requires_native_terrain; do_not_save_zero_height'))
        rr = [r for r in routes if mid in r['target_map_matches']]
        declared_npcs = sorted({int(u['attributes']['iNpcID']) for u in ui if u['attributes'].get('iNpcID')})
        entry_gaps = []
        if len(choices) != 1:
            entry_gaps.append('plane_mapping_not_unique')
        if not tr:
            entry_gaps.append('no_original_Transfer_destination')
        if len(tr) > 1:
            entry_gaps.append('multiple_Transfer_destinations; do_not_select_first_without_entry_source')
        if len(logic_ids) != 1:
            entry_gaps.append('designer_logic_missing_or_ambiguous')
        if event_ids and logic_ids and set(event_ids) != set(logic_ids):
            entry_gaps.append('UI_event_and_scene_logic_mismatch')
        if not ui:
            entry_gaps.append('no_original_Huaben_UI_row; hidden_or_other_entry_flow_not_assumed')
        if not rr:
            entry_gaps.append('no_exact_NPC131_or153_target_map')
        if declared_npcs and not any(r['npc_template_id'] in declared_npcs for r in rr):
            entry_gaps.append('UI_iNpcID_has_no_original_function_target_for_this_map')
        entries.append(dict(map_id=mid, name=(choices[0]['attributes'].get('Designer_Remark') if choices else None),
            scope=dict(in_HB_table=bool(hh), in_latest_UI=any('1694186436' in u['source'] for u in ui), in_older_UI=any('1647156802' in u['source'] for u in ui)),
            planes=descriptors, ui=ui, ui_event_ids=event_ids, scene_logic_ids=logic_ids, scene_logic_evidence=logic_by_map[mid],
            entry_transfers=transfer_candidates, navigation_references=navigation,
            npc_action_function_ids=[r['function_id'] for r in rr],
            ui_declared_npc_ids=declared_npcs,
            npc_template_action_matches=sorted({r['npc_template_id'] for r in rr}),
            special_507F=dict(candidate_from_original_UI=bool(ui), observed_native_request_for_this_map=(mid == 10352),
                admitted_variant=dict(play_type=0, inviter=0), other_variants='not_a_general_teleport; reject_unmodeled_play_types/inviters'),
            fees=dict(status='not_declared_in_recovered_Plane_Transfer_InstanceCond_entry_rows', amount=None,
                interpretation='not evidence that every other service or dungeon is free; no MapTeleport fee borrowed'),
            exit=dict(request_opcode='0x5079', request_body='one opaque byte', target='owned_active_private_context.saved_origin',
                policy='validate actor/map/instance/scene; do not accept arbitrary client return coordinates',
                native_button='QSUITopPanel.ShowPlaneButton -> human EXIT_PLANE confirmation',
                reconstruction='show original button only after active private D47; hide/revoke on scene/actor change',
                coverage='native transport is map-independent; per-map helper/context integration still required'),
            status='static_candidates_only_not_runtime_enabled', gaps=entry_gaps))

    summary = dict(hb_planes=len(hb), hb_maps=len({int(p['attributes']['dwMapId']) for p in hb}),
        hb_types=dict(Counter(p['attributes']['dwPlaneType'] for p in hb)), ui_snapshots=ui_snapshots,
        catalog_maps=len(entries), maps_with_unique_plane=sum(len(e['planes']) == 1 for e in entries),
        maps_with_transfer=sum(bool(e['entry_transfers']) for e in entries), maps_with_unique_transfer=sum(len(e['entry_transfers']) == 1 for e in entries),
        maps_with_unique_scene_logic=sum(len(e['scene_logic_ids']) == 1 for e in entries),
        maps_with_UI=sum(bool(e['ui']) for e in entries), maps_with_NPC_target=sum(bool(e['npc_action_function_ids']) for e in entries),
        npc_templates=len(templates), npc_actions=len(routes), npc_action_types=dict(Counter(str(r['function_type']) for r in routes)),
        npc_actions_with_unmodeled_conditions=sum(bool(r['gaps']) for r in routes),
        referenced_plane_conditions=len(used_condition_ids))
    return dict(schema=SCHEMA, version=1, sources=sources, summary=summary, entries=entries,
        npc_routes=routes, npc_templates=template_rows, npc_tree_nodes=tree_nodes, npc_conditions=npc_conditions,
        policy=dict(scope='union of original HB Plane table and both original Huaben UI snapshots; not every non-dungeon plane',
            single_actor_party_override='explicit user-authorized reconstructed rule; still require real owned one-member team/group where native UI expects it',
            unknown_requirements='retain and reject unless a specific documented offline replacement is implemented',
            NPC_condition37='original server implementation unavailable; never label original success; independent plane gate is an explicit reconstruction',
            scene_ready='require owned D47, terrain/physical height, private identity before NPC spawn or progress',
            progression='do not infer stage progress from static RegEventPanel order; emit real local state only',
            rewards='no quota deduction or reward merely for entry; use actual reconstructed combat outcomes'),
        protocol_evidence=dict(npc153='static/dungeons/npc_huaben_execute_native.txt', npc131='static/dungeons/npc_group_huaben_execute_native.txt',
            special507F='static/dungeons/special_entry_protocol_evidence.txt', exit5079='static/dungeons/designer_event_protocol.py'))


class AllDungeonEntryCatalog:
    """Static exact-match lookup. This does not return an approved entry quote."""
    def __init__(self, path=OUTPUT):
        self.data = _read(Path(path))
        if self.data.get('schema') != SCHEMA or self.data.get('version') != 1:
            raise ValueError('Unsupported all-dungeon catalog')
        self._maps = {e['map_id']: e for e in self.data['entries']}
        if len(self._maps) != len(self.data['entries']):
            raise ValueError('Duplicate dungeon map')

    def map(self, map_id):
        return copy.deepcopy(self._maps.get(map_id))

    def npc_action(self, template_id, function_id):
        matches = [r for r in self.data['npc_routes'] if r['npc_template_id'] == template_id and r['function_id'] == function_id]
        if len(matches) != 1:
            return None
        return copy.deepcopy(matches[0])

    def special_candidate(self, map_id, *, play_type=0, inviter=0):
        if type(map_id) is not int or type(play_type) is not int or type(inviter) is not int:
            raise ValueError('Original integer special-entry fields required')
        entry = self._maps.get(map_id)
        if not entry or not entry['ui'] or len(entry['planes']) != 1 or play_type != 0 or inviter != 0:
            return None
        return copy.deepcopy(entry)

    def exit_logic_map(self):
        """Verified static bindings for parent-owned original UI context guards."""
        return {mid: entry['scene_logic_ids'][0] for mid, entry in self._maps.items()
                if len(entry['scene_logic_ids']) == 1 and
                (not entry['ui_event_ids'] or entry['ui_event_ids'] == entry['scene_logic_ids'])}

    def instance_ui_context(self, map_id, *, actor, instance, scene):
        """Only format after the caller proves D47 and active private ownership.

        The caller must retain the exact origin separately, revoke on transfer,
        and check actual native map/player readiness. Static lookup is not proof
        that the actor is in an instance; no process is queried here.
        """
        if type(map_id) is not int or map_id not in self.exit_logic_map():
            raise ValueError('Unverified map-to-logic exit binding')
        if any(type(v) is not int or not 0 < v < 2**64 for v in (actor, instance)):
            raise ValueError('Owned original actor and private instance required')
        if type(scene) is not str or uuid.UUID(scene).hex != scene:
            raise ValueError('Current private scene UUID required')
        return dict(active=True, actor=str(actor), instance=str(instance), map_id=map_id,
                    logic_id=self.exit_logic_map()[map_id], scene=scene)


if __name__ == '__main__':
    result = build()
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    catalog=AllDungeonEntryCatalog()
    bindings=dict(schema='tianya-all-original-dungeon-exit-bindings',version=1,
        catalog='static/dungeons/all_entry_catalog.json',
        catalog_sha256=hashlib.sha256(OUTPUT.read_bytes()).hexdigest(),
        event_logics=catalog.exit_logic_map(),
        blocked_maps=[e['map_id'] for e in result['entries'] if e['map_id'] not in catalog.exit_logic_map()],
        guards=['Owned active private instance and actual map must match.',
            'Only arm after own D47 and native sceneReady; exact origin stays in server state.',
            'Revoke and HidePlaneUI on transfer, role switch, logout or context invalidation.',
            'Show original public button only; human click and confirmation send original 5079.',
            'Never grant exit because the static map ID alone appears in this list.'])
    (DATA/'all_entry_exit_bindings.json').write_text(json.dumps(bindings,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'], ensure_ascii=False))
