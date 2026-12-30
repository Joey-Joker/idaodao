"""Snapshot local saves and reviewed source before enabling identity adapters.

No game start/stop and no role/save modification. --enable writes only the
separate feature flag after the recoverable snapshot and SHA manifest exist.
"""
import argparse,datetime,hashlib,json,os,shutil,tempfile,uuid
from pathlib import Path

HERE=Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--enable',action='store_true');args=parser.parse_args()
    flag=HERE/'offline_identity_rules.json'
    if flag.exists():
        old=json.loads(flag.read_text(encoding='utf8'))
        if old.get('version')!=1 or old.get('policy')!='offline-original-cost-identity-v1':raise RuntimeError('Existing identity flag has an unknown policy')
    root=HERE/'deployment_backups'/('identity_before_first_load_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8])
    root.mkdir(parents=True,exist_ok=False)
    paths=set()
    for pattern in ('offline_*.json','role_*.json','role_client_settings_*.bin','identity*.py','native_identity*.py'):
        paths.update(p for p in HERE.glob(pattern) if p.is_file())
    # A coordinated restart also loads shared bag/gift/jump/dungeon fixes.
    # Retain the small source/config layer together with each atomic role save.
    for pattern in ('*.py','*.js','*.ps1','*.cmd','*.flag'):
        paths.update(p for p in HERE.glob(pattern) if p.is_file())
    paths.update(p for p in (HERE/'static/gifts').glob('*.json') if p.is_file())
    paths.update(HERE/name for name in ('career_session.py','native_items.py','native_purchase_store.py',
        'native_inventory_store.py','native_inventory_transfer.py','native_mall_catalog.py','native_growth_profile.py',
        'native_bag_sort.py','npc_terrain.py','offline_prototype.py','native_market.py','native_npc_shops.py'))
    paths.update(HERE.glob('identity*.js'))
    # Retain immutable resource dependencies together with the source release.
    # New skill adapters must be recoverable with their exact captured data.
    release=HERE/'static/learning/skills_release_freeze.json'
    if release.exists():
        frozen=json.loads(release.read_bytes());paths.add(release)
        for relative in frozen['sources']:
            source=(HERE/relative).resolve()
            if not source.is_relative_to(HERE.resolve())or not source.is_file():
                raise ValueError('Release backup source outside workspace or missing')
            paths.add(source)
    for path in (HERE/'static/identity').rglob('*'):
        if path.is_file() and '__pycache__'not in path.parts:paths.add(path)
    manifest={'kind':'identity-before-first-load','original_flag_exists':flag.exists(),'files':[],'saves_untouched':True}
    for path in sorted(paths):
        relative=path.relative_to(HERE);target=root/relative;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(path,target);raw=target.read_bytes()
        manifest['files'].append({'path':relative.as_posix(),'size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
    (root/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    if args.enable:
        config={'version':1,'enabled':True,'policy':'offline-original-cost-identity-v1',
            'active':['original_identity_core','vitality_original_level_cap_once','original_daily_literal_recovery',
                      'original_cost_cooking','weighted_base_manufacturing','identity_equipment_container7',
                      'owned_free_performance','owned_learned_solo_original_music','local_original_area_fishing','original_atlas_with_scoped_local_conditions',
                      'owned_arrest_escort','modern_treasure','original_point_hunting_capture','owned_pet_cages_follow',
                      'owned_npc_assassination','paid_credit_identity_reset','permanent_and_consumable_cook_boxes',
                      'user_daily_limited_silver_supplies','owned_private_city_jobs','owned_local_merchant_allocation',
                      'user_selected_hunting_talents_150','user_music_complete_self_gain_10_minutes',
                      'user_original_qualified_self_pet_propagation','owned_pet_rename_release',
                      'user_escort_flag_silver5000_daily10_with_native_ui_proof'],
            'continuous_vitality':{'policy':'user-offline-one-percent-cap-per-minute-v1','period_seconds':60,
                                  'original_maximum':True,'fraction_numerator':1,'fraction_denominator':100},
            'vitality_medicines':'original_amounts_original_day_week_limits_server_cd200ms',
            'hunting_precision':{'policy':'offline-user-selected-hunting-base150-additive-native-talent-v1',
                                 'critical_base_percent':150,'bonus_mode':'original_bonus_added_as_percentage_points',
                                 'original_probability_and_talent_costs':True},
            'music_self_gain':{'policy':'offline-music-original-flat-self-completion-v1','duration_ms':600000,
                               'song_ids':[1,7,9],'actual_learned_strengthening':True,'offline_remaining_preserved':True,
                               'activation_and_duration_local_policy':True,'original_flat_buff_values':True},
            'pet_propagation':{'policy':'offline-original-table-pet-propagation-v1','original_silver_fee':True,
                               'original_qualification':True,'probability_units':'local-percent',
                               'draw_order':'twins-once-then-independent-child-new-then-parent-fallback',
                               'parent_fallback':'local-uniform-parent','purity':'parent-mean-floor-original-minimum',
                               'original_purity_maximum_recovered':False,'skills':'offspring-original-pool-on-adoption',
                               'self_actor_pair':'local-owner-in-both-original-fields','cage_subtype':17},
            'user_escort_flag_supply':{'price_silver':5000,'daily_limit':10,'user_approved':True,
                                      'requires_native_ui_ready':True,'live_native_ui_verified':False},
            'local_supply_ui':{'enabled':True,'shop_id':3023,'flag_price_silver':5000,'flag_daily_limit':10,
                               'backend_requires_native_ready':True,'native_ui_live_verified':False,
                               'label_mode':'original_system_notice_1343_type28'},
            'pet_management':{'policy':'offline-pet-management-free-rename-unrecovered-original-fee-v1',
                              'rename_price':0,'original_rename_fee':'unresolved','name_max_utf8_bytes':31,
                              'release_cancels_follow_atomically':True},
            'pending':['music_regeneration_aftersound_and_other_terminal_effects','city_story_social_and_extended_activities','merchant_extended_branches',
                       'remaining_identity_activities'],
            'backup':str(root)}
        fd,temporary=tempfile.mkstemp(prefix=flag.name+'.',suffix='.tmp',dir=HERE)
        try:
            with os.fdopen(fd,'w',encoding='utf8') as out:json.dump(config,out,ensure_ascii=False,indent=2);out.write('\n');out.flush();os.fsync(out.fileno())
            os.replace(temporary,flag)
        finally:
            if os.path.exists(temporary):os.unlink(temporary)
    print(json.dumps({'backup':str(root),'files':len(paths),'flag_enabled':args.enable},ensure_ascii=False))

if __name__=='__main__':main()
