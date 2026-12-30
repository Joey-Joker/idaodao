"""One-shot original identity resources, ReadProcessMemory only.

No injection, hooks, native target calls, writes, UI actions or start/stop.
The exact owned session, creation time, executable hash and selected RID are
checked before and after reading. Parent reviews/runs this script separately.
"""
import argparse,ctypes as c,datetime,hashlib,json,struct
from ctypes import wintypes as w
from pathlib import Path


def main():
    import offline_prototype as owned
    from read_panel_attributes import MODULEENTRY32W
    from static.identity.skill_effect_reader import read_identity_skills
    from static.identity.treasure_activity_reader import read_treasure_resources,SKILL_IDS,DROP_IDS,NPC_IDS
    from static.identity.fishing_resource_reader import read_fishing_region_groups,read_fishing_skill_resources,read_fishing_item_resources,read_fishing_equipment_resources
    from identity_fishing_regions import RegionCatalog
    parser=argparse.ArgumentParser()
    parser.add_argument('--session')
    parser.add_argument('--map',dest='expected_map',type=int,default=10011)
    parser.add_argument('--equipment-only',action='store_true')
    parser.add_argument('--vitality-items-only',action='store_true')
    parser.add_argument('--identity-rules-only',action='store_true')
    parser.add_argument('--hunting-items-only',action='store_true')
    parser.add_argument('--trap-table-only',action='store_true')
    parser.add_argument('--identity-supplies-only',action='store_true')
    parser.add_argument('--cook-boxes-only',action='store_true')
    parser.add_argument('--music-npc-only',action='store_true')
    parser.add_argument('--skill-effects-only',action='store_true')
    parser.add_argument('--music-leaves-only',action='store_true')
    parser.add_argument('--escort-supplies-only',action='store_true')
    parser.add_argument('--current-map',action='store_true')
    args=parser.parse_args()
    if args.current_map and not(args.music_npc_only or args.skill_effects_only or args.music_leaves_only or args.escort_supplies_only):raise RuntimeError('Automatic live-map guard is only for bounded global life-skill tables')
    if sum((args.equipment_only,args.vitality_items_only,args.identity_rules_only,args.hunting_items_only,args.trap_table_only,args.identity_supplies_only,args.cook_boxes_only,args.music_npc_only,args.skill_effects_only,args.music_leaves_only,args.escort_supplies_only))>1:raise RuntimeError('Choose one bounded activity resource scope')
    if args.session and (len(args.session)!=32 or any(x not in '0123456789abcdef' for x in args.session)):raise RuntimeError('session identifier')
    matches=[]
    for path in owned.RUNS.glob('*.json'):
        if len(path.stem)!=32 or any(x not in '0123456789abcdef' for x in path.stem):continue
        if args.session and path.stem!=args.session:continue
        record=owned.load_record(path)
        if record.get('state')!='running' or not record.get('game'):continue
        check=owned.owned_handle(record['game'])
        if check:owned.close(check);matches.append((path,record))
    if len(matches)!=1:raise RuntimeError('Expected exactly one live owned offline game')
    path,record=matches[0];target=record['game']
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise RuntimeError('Client build changed')
    if args.music_npc_only or args.skill_effects_only or args.music_leaves_only or args.escort_supplies_only:
        # Global cached tables need no public-map area lookup. Keep the exact
        # caller-selected live map guard before/after the bounded read.
        if type(args.expected_map)is not int or not 0<args.expected_map<2**31:raise RuntimeError('Expected current map required')
        region_ids=[]
    else:
        region_ids=sorted({i for r in RegionCatalog().fishing_refreshes(args.expected_map) for i in r['region_ids']})
        if args.expected_map!=10011 or len(region_ids)!=152:raise RuntimeError('Activity read requires original current Jiangnan152 requested area IDs')
    request={'schema':'original-activity-batch-request-v1','map_id':args.expected_map,'area_ids':region_ids,'treasure_skills':list(SKILL_IDS),'treasure_drops':list(DROP_IDS),'treasure_npcs':list(NPC_IDS),'equipment_only':args.equipment_only,'include_all_identity_equipment':args.equipment_only,'vitality_items_only':args.vitality_items_only,'identity_rules_only':args.identity_rules_only}
    request['hunting_items_only']=args.hunting_items_only
    request['trap_table_only']=args.trap_table_only
    request['identity_supplies_only']=args.identity_supplies_only
    request['cook_boxes_only']=args.cook_boxes_only
    request['music_npc_only']=args.music_npc_only
    request['skill_effects_only']=args.skill_effects_only
    request['music_leaves_only']=args.music_leaves_only
    request['escort_supplies_only']=args.escort_supplies_only
    request['derive_map_before_read']=args.current_map
    raw=json.dumps(request,sort_keys=True).encode('utf8')
    api=owned.api
    snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
    first=api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    following=api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
    read=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
    handle=owned.open_process(0x1000|0x10,False,target['pid']);owned.checked(handle)
    expected={k:target[k] for k in ('exe','created')}
    def same_process():
        if owned.identity(handle)!=expected:raise RuntimeError('Owned process identity changed')
    remaining=256*1024*1024
    def rd(address,size):
        nonlocal remaining
        if type(address)is not int or not 0x10000<=address<0x800000000000 or not 0<=size<=65536 or size>remaining:raise RuntimeError('Activity global read bounds')
        remaining-=size
        buffer=c.create_string_buffer(size);count=c.c_size_t()
        owned.checked(read(handle,address,buffer,size,c.byref(count)))
        if count.value!=size:raise RuntimeError('Partial process read')
        return buffer.raw
    try:
        same_process();snap=snapshot(0x8|0x10,target['pid'])
        if snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
        try:
            module=MODULEENTRY32W();module.dwSize=c.sizeof(module);ok=first(snap,c.byref(module));base=None
            while ok:
                if Path(module.szExePath).resolve()==owned.EXE.resolve():base=module.modBaseAddr;break
                ok=following(snap,c.byref(module))
            if base is None:raise RuntimeError('Owned main module not found')
        finally:owned.close(snap)
        at=lambda va:base+va-0x400000
        cache=struct.unpack('<Q',rd(at(0x67efa30),8))[0]
        if not cache:raise RuntimeError('Owned self cache unavailable')
        def actor():
            hi,lo=struct.unpack('<II',rd(cache+0x10,8))
            return ((hi^0xa59cf5b6)<<32)|(lo^0xa59cf5b6)
        selected=[]
        with path.with_suffix('.server.jsonl').open(encoding='utf-8') as logs:
            for line in logs:
                if not line.endswith('\n'):continue
                event=json.loads(line)
                if event.get('kind')=='local_role_selected':selected.append(event)
        owner=actor()
        if not selected or selected[-1]['actor']!=owner:raise RuntimeError('Self RID differs from selected owned role')
        if args.current_map:
            args.expected_map=struct.unpack('<I',rd(at(0x67ef9e4),4))[0]
            if not 0<args.expected_map<2**31:raise RuntimeError('Owned current map invalid')
            request['map_id']=args.expected_map;raw=json.dumps(request,sort_keys=True).encode('utf8')
        if struct.unpack('<I',rd(at(0x67ef9e4),4))[0]!=args.expected_map:raise RuntimeError('Owned current map differs from the requested exact map')
        from identity_vitality_items_reader import read_vitality_items
        data={} if args.identity_rules_only or args.hunting_items_only or args.trap_table_only or args.identity_supplies_only or args.cook_boxes_only or args.music_npc_only or args.skill_effects_only or args.music_leaves_only or args.escort_supplies_only else {'vitality_items':read_vitality_items(rd,base)} if args.vitality_items_only else {'fishing_equipment':read_fishing_equipment_resources(rd,base,include_all_identity=True)} if args.equipment_only else {'treasure':read_treasure_resources(rd,base),
              'treasure_skills':read_identity_skills(rd,base,list(SKILL_IDS),full_ids=SKILL_IDS),
              'fishing_regions':read_fishing_region_groups(rd,base,args.expected_map,region_ids),
              'fishing_skills':read_fishing_skill_resources(rd,base),
              'fishing_items':read_fishing_item_resources(rd,base)}
        if args.hunting_items_only:
            from identity_hunting_reader import read_hunting_reward_items
            data={'hunting_items':read_hunting_reward_items(rd,base,include_capture=True)}
        if args.trap_table_only:
            from identity_hunting_reader import read_hunting_trap_table
            data={'trap_table':read_hunting_trap_table(rd,base)}
        if args.identity_supplies_only:
            from identity_supply_reader import read_identity_supplies
            from identity_hunting_reader import read_hunting_mode_buffs
            data={'identity_supplies':read_identity_supplies(rd,base),'hunting_mode_buffs':read_hunting_mode_buffs(rd,base)}
        if args.cook_boxes_only:
            from identity_cook_boxes_reader import read_cook_box_resources
            data={'cook_boxes':read_cook_box_resources(rd,base),
                  'assassination_skills':read_identity_skills(rd,base,[2117001],full_ids=[2117001])}
        if args.music_npc_only:
            from identity_music_reader import read_music_resources
            from identity_contract_npc_reader import read_npc_metadata
            from static.identity.city_map_reader import read_city_map_config
            music_ids=list(range(340001,340016))
            data={'music':read_music_resources(rd,base),
                  'music_skills':read_identity_skills(rd,base,music_ids,full_ids=music_ids),
                  'identity_npcs':read_npc_metadata(rd,base),
                  'city_map_config':read_city_map_config(rd,base)}
        if args.music_leaves_only:
            from identity_music_leaf_reader import read_music_leaf_resources
            from identity_hunting_radar_reader import read_hunting_radar_behavior
            data={'music_leaves':read_music_leaf_resources(rd,base),
                  'hunting_radar':read_hunting_radar_behavior(rd,base)}
        if args.escort_supplies_only:
            from identity_escort_supply_reader import read_escort_supplies
            data={'escort_supplies':read_escort_supplies(rd,base)}
        if args.skill_effects_only:
            from identity_music_effect_reader import read_music_effect_resources
            data={'life_skill_effects':read_music_effect_resources(rd,base,extra_exact_buff_ids=(100015,))}
            # Coordinated passive check of the exact original spectate-manager
            # guard which can discard a3FD. Never invoke its exit or write it.
            spectator=struct.unpack('<Q',rd(at(0x67f0e70),8))[0]
            if spectator:
                raw_spectator=rd(spectator,0x40)
                if struct.unpack('<Q',rd(at(0x67f0e70),8))[0]!=spectator or rd(spectator,0x40)!=raw_spectator:
                    raise RuntimeError('Spectator guard changed during bounded read')
                vtable=struct.unpack_from('<Q',raw_spectator)[0]
                data['spectator_guard']={'read_only':True,'global_va':'0x67f0e70','pointer':hex(spectator),
                    'raw':raw_spectator.hex(),'vtable':hex(vtable),'expected_vtable_va':'0x576f5c8',
                    'vtable_matches':vtable==at(0x576f5c8),'flag_at8':raw_spectator[8]}
            else:data['spectator_guard']={'read_only':True,'global_va':'0x67f0e70','pointer':'0x0'}
        if args.identity_rules_only:
            from identity_vitality_items_reader import read_vitality_item_limits,read_vitality_item_details
            from identity_performance_reader import read_atlas_conditions
            previous=json.loads((owned.HERE/'static/identity/activity_resources_20261101_083330.json').read_text(encoding='utf8'))
            data={'vitality_limits':read_vitality_item_limits(rd,base),
                  'vitality_details':read_vitality_item_details(rd,base,previous['snapshot']['vitality_items']['rows'])}
            try:data['atlas_conditions']=read_atlas_conditions(rd,base)
            except (ValueError,OSError) as error:data['atlas_conditions_error']=str(error)
        same_process()
        if actor()!=owner or struct.unpack('<Q',rd(at(0x67efa30),8))[0]!=cache or struct.unpack('<I',rd(at(0x67ef9e4),4))[0]!=args.expected_map:raise RuntimeError('Owned role/map changed during snapshot')
        out={'read_only':True,'method':'ReadProcessMemory','session':path.stem,'game':target,
             'module_base':hex(base),'exe_sha256':owned.EXPECTED_EXE,'actor':owner,
             'request_sha256':hashlib.sha256(raw).hexdigest(),'request':request,'snapshot':data,'remaining_global_byte_budget':remaining}
    finally:owned.close(handle)
    dest=owned.HERE/'static/identity'/('activity_resources_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'.json')
    dest.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'path':str(dest),'session':path.stem,'sections':list(data)},ensure_ascii=False))


if __name__=='__main__':
    try:main()
    except Exception:
        import traceback
        path=Path(__file__).resolve().parent/'static/identity/activity_read_last_error.txt'
        path.write_text(traceback.format_exc(),encoding='utf8')
        raise
