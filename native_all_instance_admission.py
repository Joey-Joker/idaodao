"""Original dungeon entries and the Jiuhua weekly arena with offline admission rules.

Pure quotes only: no Store, team mutation, packets, combat, rewards or native
execution. Original levels remain mandatory. One-character party and unlimited
attempts are explicit user-authorized rules; exactly two original quest gates
are replaced because story progression is not implemented in this offline mode.
NPC graph predicates are not globally granted by these direct-plane quotes.
"""
from collections.abc import Mapping
from pathlib import Path
import copy,datetime,hashlib,json,math,re,time
from all_dungeon_entry_catalog import AllDungeonEntryCatalog
from native_instance_catalog import InstanceCatalog as LegacyInstanceCatalog,SUPPORTED_PLANES

HERE=Path(__file__).resolve().parent
NPC_FUNCTION_SOURCE='static/npc/NpcFuncListTable.json'
RULE='offline-all-dungeons-original-attributes-single-actor-unlimited-v1'
QUEST_OVERRIDES={11624:(13108,'10391'),11625:(13109,'10391')}

def _int(value,label,minimum=0,maximum=0x7fffffff):
    if type(value)is not int or not minimum<=value<=maximum:raise ValueError('Invalid '+label)
    return value

def _conditions(attributes):
    rows=[]
    for key,value in attributes.items():
        match=re.fullmatch(r'Cond([0-9]+)Type',key)
        if not match:continue
        stem='Cond'+match[1]
        rows.append(dict(slot=int(match[1]),type=value,params={k.removeprefix(stem):v for k,v in attributes.items() if k.startswith(stem+'Param')}))
    return sorted(rows,key=lambda row:row['slot'])

class AllInstanceAdmission:
    def __init__(self,catalog=None,legacy=None,*,verify_sources=True,wall_clock=time.time):
        self.wall_clock=wall_clock
        self.rule_version=RULE
        self.attribute_policy='original_hp_attack_defense_no_scaling_no_damage_compensation'
        self.all=catalog or AllDungeonEntryCatalog();self.legacy=legacy or LegacyInstanceCatalog()
        self.data=copy.deepcopy(self.all.data)
        if self.data.get('schema')!='tianya-all-original-dungeon-entry-catalog' or self.data.get('version')!=1:
            raise ValueError('Original all-entry resource catalog required')
        npc_functions=(HERE/NPC_FUNCTION_SOURCE).read_bytes()
        if verify_sources:
            for ref,source in self.data['sources'].items():
                raw=npc_functions if ref==NPC_FUNCTION_SOURCE else (HERE/ref).read_bytes()
                if hashlib.sha256(raw).hexdigest()!=source['sha256']:
                    raise ValueError('Original all-entry source hash mismatch: '+ref)
        if catalog is None:
            from native_all_dungeon_content import kuilei_arena
            self.data['entries'].append(copy.deepcopy(kuilei_arena()['entry']))
        self._entries={};self._maps={}
        for row in self.data['entries']:
            if len(row['planes'])!=1 or len(row['entry_transfers'])!=1:raise ValueError('Nonunique original plane/Transfer mapping')
            descriptor=row['planes'][0];pid=descriptor['plane_id'];mid=row['map_id']
            if pid in self._entries or mid in self._maps:raise ValueError('Duplicate original dungeon map/plane')
            if pid in SUPPORTED_PLANES:entry=self.legacy.resolve_plane(pid)
            else:entry=self._resolve_descriptor(row)
            if entry['map_id']!=mid:raise ValueError('Original dungeon identity mismatch')
            self._entries[pid]=entry;self._maps[mid]=pid
        entry_functions={route['function_id'] for route in self.data['npc_routes'] if route['function_type']==153}
        self._npc_conditions={row['id']:row['arrays'] for row in json.loads(npc_functions)['rows']
                              if row['id'] in entry_functions}

    def kuilei_open(self):
        stamp=datetime.datetime.fromtimestamp(self.wall_clock(),datetime.timezone(datetime.timedelta(hours=8)))
        return stamp.weekday()>=4 and stamp.hour>=12

    def _ref(self,ref):
        source=self.data['sources'][ref]
        return dict(file=Path(ref).name,sha256=source['sha256'],source_offset=source.get('tablebin_offset'))

    def _resolve_descriptor(self,row):
        descriptor=row['planes'][0];plane=descriptor['original']['attributes'];gate=descriptor['active_gate']
        if gate['status']!='unique_original_row' or len(gate['candidates'])!=1:raise ValueError('Missing or ambiguous original instance check')
        check=gate['candidates'][0];attributes=check['attributes'];destination=row['entry_transfers'][0]['original']
        transfer=destination['attributes'];mid=row['map_id']
        if int(plane['dwMapId'])!=mid or int(transfer['MapId'])!=mid:raise ValueError('Original Transfer map mismatch')
        direction=math.radians(float(transfer.get('Direction',0)))
        if not math.isfinite(direction):raise ValueError('Invalid original instance direction')
        return dict(plane_id=int(plane['dwPlaneId']),map_id=mid,normal_map_id=int(plane['dwNormalMapId']),
            name=plane['Designer_Remark'],plane_type=plane['dwPlaneType'],huaben_mode=int(plane['iHuabenMode']) if 'iHuabenMode' in plane else None,
            original_max_players=int(plane.get('nSystemPlaneMaxPlayer',1)),transfer_id=int(transfer['TransferId']),
            location=dict(map_id=mid,x=int(transfer['PosX']),y=int(transfer['PosY']),z=int(transfer['PosZ']) if 'PosZ' in transfer else None,
                layer=int(transfer.get('Layer',0)),direction=direction),
            location_provenance=dict(source_has_z='PosZ' in transfer,source_has_layer='Layer' in transfer,source_has_direction='Direction' in transfer,
                missing_height='native_terrain_required',absent_layer_policy='local_ground_layer_zero',absent_direction_policy='local_zero_radians'),
            enter_check_id=gate['id'],conditions=_conditions(attributes),
            limit=dict(type=plane.get('enEnterLimitType'),count=int(plane['nLimitCount']) if 'nLimitCount' in plane else None),
            raw_plane=copy.deepcopy(plane),raw_enter_check=copy.deepcopy(attributes),raw_transfer=copy.deepcopy(transfer),
            sources=dict(planes=self._ref(descriptor['original']['source']),conditions=self._ref(check['source']),transfers=self._ref(destination['source'])),
            scene_logic_id=row['scene_logic_ids'][0] if len(row['scene_logic_ids'])==1 else None)

    def resolve_plane(self,plane_id):
        _int(plane_id,'plane ID',1)
        if plane_id not in self._entries:raise ValueError('Unknown original dungeon plane')
        return copy.deepcopy(self._entries[plane_id])

    def resolve_map(self,map_id):
        _int(map_id,'map ID',1)
        if map_id not in self._maps:raise ValueError('Unknown original dungeon map')
        return self.resolve_plane(self._maps[map_id])

    def quote_entry(self,role,plane_id,party_mode='solo'):
        if not isinstance(role,Mapping):raise ValueError('Role mapping required')
        actor=_int(role.get('actor_id'),'actor ID',1,2**64-1);level=_int(role.get('level'),'role level',1)
        entry=self.resolve_plane(plane_id);blockers=[];overrides=[];requirements=[]
        if entry['map_id']==10127 and not self.kuilei_open():
            blockers.append(dict(code='weekly_arena_closed',hours='每周五至周日每天中午十二点至午夜'))
        shared=party_mode=='shared_longshou'and plane_id==504306 and entry['map_id']==10906 and entry['plane_type']=='E_PLANETYPE_TEAM'
        leizang=(party_mode in('shared_leizang','shared_azhu')and(plane_id,entry['map_id'])in((512015,11617),(512016,11618))
            and entry['plane_type']=='E_PLANETYPE_RAID')
        bamen=(party_mode in('shared_bamen','shared_miaotianwang')and(plane_id,entry['map_id'])in((508499,11305),(508496,11496))
            and entry['plane_type']=='E_PLANETYPE_TEAM'and entry['original_max_players']==5)
        if bamen:requirements.append('actual_shared_bamen_membership'if party_mode=='shared_bamen'else'actual_shared_miaotianwang_membership')
        elif shared:requirements.append('actual_shared_longshou_membership')
        elif leizang:requirements.append('actual_raid_member_of_leader_current_azhu_instance'
            if party_mode=='shared_azhu'else'actual_raid_member_of_leader_current_leizang_instance')
        elif party_mode!='solo':blockers.append(dict(code='unsupported_party_mode',value=party_mode))
        kind=entry['plane_type']
        if kind not in ('E_PLANETYPE_SINGLE','E_PLANETYPE_TEAM','E_PLANETYPE_RAID','E_PLANETYPE_CT_OBSESSION'):
            blockers.append(dict(code='unknown_plane_type',value=kind))
        elif kind!='E_PLANETYPE_SINGLE' and party_mode=='solo':
            overrides.append(dict(code='offline_one_actor_party',authorization='user_explicit_all_offline_dungeons',
                original_plane_type=kind,original_max_players=entry['original_max_players']))
        for condition in entry['conditions']:
            kind=condition['type'];params=condition['params']
            if kind=='E_ICT_LEVEL' and set(params)=={'Param1'} and re.fullmatch('[0-9]+',params['Param1']):
                minimum=int(params['Param1'])
                if entry['map_id']==10127:
                    from native_all_dungeon_content import kuilei_arena
                    minimum=max(minimum,kuilei_arena()['entry']['reference_minimum_level'])
                if minimum<=0:blockers.append(dict(code='unknown_level_condition',condition=copy.deepcopy(condition)))
                elif level<minimum:blockers.append(dict(code='level_too_low',required=minimum,actual=level))
            elif kind in ('E_ICT_TEAM','E_ICT_RAID') and party_mode=='solo' and params and set(params)<= {'Param1','Param2','Param3'} and all(re.fullmatch('-?[0-9]+',v) for v in params.values()):
                overrides.append(dict(code='offline_one_actor_condition',condition=copy.deepcopy(condition),authorization='user_explicit_all_offline_dungeons'))
            elif(leizang and kind=='E_ICT_RAID'and params=={'Param2':'2','Param3':str(entry['original_max_players'])}):
                requirements.append('raid_type_two_and_original_map_capacity')
            elif (kind=='E_ICT_QUEST_COMPLETED' and entry['map_id'] in QUEST_OVERRIDES
                    and QUEST_OVERRIDES[entry['map_id']]==(entry['enter_check_id'],params.get('Param1')) and set(params)=={'Param1'}):
                overrides.append(dict(code='offline_exact_quest_gate_without_story',map_id=entry['map_id'],quest_id=10391,
                    enter_check_id=entry['enter_check_id'],condition=copy.deepcopy(condition),authorization='user_explicit_all_offline_rule_reconstruction'))
            else:blockers.append(dict(code='unknown_instance_condition',condition=copy.deepcopy(condition)))
        original=entry['limit']
        known_limit=((original['type']=='E_PELT_NONE' and original['count']==0) or
            (original['type']=='E_PELT_WEEKLY' and type(original['count'])is int and original['count']>0) or
            (original['type'] is None and original['count'] is None and entry['map_id'] in (10127,10190,10191,10192,10193)))
        if not known_limit:blockers.append(dict(code='unknown_entry_limit',limit=copy.deepcopy(original)))
        else:overrides.append(dict(code='offline_unlimited_attempts',original_limit=copy.deepcopy(original),
            authorization='user_explicit_all_offline_dungeons',reservation_delta=0))
        if entry['location']['z'] is None:requirements.append('native_terrain_height_before_scene_commit')
        requirements.append('remember_exact_origin_for_return')
        # Same quote field names/schema as the original5-map adapter. Effective
        # NONE/0 prevents old callers accidentally reserving an original weekly
        # quota; the real original quota remains in entry.limit and overrides.
        return dict(schema='tianya-local-instance-entry-quote',version=1,allowed=not blockers,actor_id=actor,plane_id=plane_id,
            map_id=entry['map_id'],party_mode=party_mode,location=copy.deepcopy(entry['location']),entry=entry,
            blockers=blockers,policy_overrides=overrides,limit=dict(type='E_PELT_NONE',count=0,used=None,reservation_delta=0),
            requirements=requirements,npc_leaf_authorized=False,cost_status='no_cost_field_in_recovered_entry_resources',
            encounter_status='not_implied_by_entry_quote',rewards_status='not_restored')

    def resolve_npc_leaf(self,npc_template,function_id):
        _int(npc_template,'NPC template',1);_int(function_id,'NPC function ID',1)
        route=self.all.npc_action(npc_template,function_id)
        if not route or route['function_type']!=153:raise ValueError('Not an exact original NPC153 entry action')
        tree=self.data['npc_tree_nodes'][str(function_id)]
        if any(tree['arrays'].get('child_idx',[])):raise ValueError('Original NPC entry action is not a leaf')
        params=route['parameters']
        if len(params)!=4 or len(route['target_map_matches'])!=1 or params[0]!=route['target_map_matches'][0]:
            raise ValueError('NPC parameter0 is not an exact original map target')
        target=self.resolve_map(params[0])
        ancestor_reasons=[];previous=None
        for fid in route['path']:
            node=self.data['npc_tree_nodes'].get(str(fid))
            if node is None:
                ancestor_reasons.append('missing_tree_node');continue
            arrays=node['arrays']
            if int(node['attributes'].get('iEntryID',0))!=npc_template:ancestor_reasons.append('wrong_original_NPC_tree_owner')
            if previous is not None and fid not in previous['arrays'].get('child_idx',[]):ancestor_reasons.append('broken_original_NPC_ancestry')
            previous=node
            if 'cond_idx_lst' not in arrays:ancestor_reasons.append('missing_condition_array')
            for cid in arrays.get('cond_idx_lst',[]):
                if not cid:continue
                condition=self.data['npc_conditions'].get(str(cid))
                if condition is None:ancestor_reasons.append('missing_condition:'+str(cid))
                elif condition['attributes'].get('iType')!='0':ancestor_reasons.append('unknown_condition_type:'+str(condition['attributes'].get('iType')))
            if 'questCond_lst' not in arrays:ancestor_reasons.append('missing_quest_conditions')
            elif any(int(q['attributes'].get('iId',-1))!=0 or int(q['attributes'].get('eIdType',-1))!=0 for q in arrays['questCond_lst']):ancestor_reasons.append('unknown_quest_requirement')
        if npc_template==10105543 and target['plane_id'] in SUPPORTED_PLANES:
            result=self.legacy.resolve_npc_leaf(npc_template,function_id)
            additional=sorted(set(ancestor_reasons)-set(result['blockers']))
            if additional:
                result['blockers'].extend(additional);result['supported']=False
            return result
        conditions=self._npc_conditions.get(function_id);reasons=list(route['gaps'])+ancestor_reasons
        if conditions is None:reasons.append('missing_original_legacy_function_conditions')
        if any(params[1:]):reasons.append('unrecovered_entry_variant_parameters')
        if route['path'][0] not in self.data['npc_templates'][str(npc_template)]['root_ids']:reasons.append('entry_root_not_owned_by_original_template')
        return dict(npc_template=npc_template,function_id=function_id,map_id=target['map_id'],plane_id=target['plane_id'],
            function_type=153,function_params=copy.deepcopy(params),path=copy.deepcopy(route['path']),
            conditions=copy.deepcopy(conditions) if conditions is not None else {},supported=not reasons,blockers=sorted(set(reasons)),
            native_function_capture_verified=False,source=dict(file='all_entry_catalog.json',
                sha256=hashlib.sha256((HERE/'static/dungeons/all_entry_catalog.json').read_bytes()).hexdigest(),source_offset=None),
            ancestor_condition_evidence={str(cid):copy.deepcopy(self.data['npc_conditions'].get(str(cid))) for cid in route['inherited_condition_ids']})

    def quote_npc_entry(self,role,npc_template,function_id,party_mode='solo'):
        binding=self.resolve_npc_leaf(npc_template,function_id);plan=self.quote_entry(role,binding['plane_id'],party_mode)
        plan['npc_binding']=binding
        plan['blockers'].extend(dict(code='npc_leaf_condition_unrecovered',reason=r) for r in binding['blockers'])
        plan['allowed']=not plan['blockers'];plan['npc_leaf_authorized']=binding['supported']
        return plan

# Alternative familiar constructor name for callers replacing the old catalog.
InstanceCatalog=AllInstanceAdmission
