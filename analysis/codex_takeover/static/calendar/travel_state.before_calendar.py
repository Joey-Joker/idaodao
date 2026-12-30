"""Transport reservation/location journal, committed with the same wallet."""
import copy,math,re

def default_progress():return dict(location=None,pending=None,history={},instance=None,entries={})

def instance(value,*,actor=None,player_hp=None,source_version=25):
    if value is None:return
    required={'id','plane_id','map_id','origin','location','created','phase','session','hp','dead','casts'}
    if type(value) is not dict or not required<=set(value)or set(value)-required-{'mechanics'}:raise ValueError('Invalid local instance progress')
    for key in ('id','plane_id','map_id','created'):
        if type(value[key]) is not int or not 0<=value[key]<(2**64 if key=='id' else 2**31):raise ValueError('Invalid local instance '+key)
    if not value['id'] or not value['plane_id'] or not value['map_id']:raise ValueError('Missing local instance identity')
    location(value['origin']);location(value['location'])
    if value['location']['map_id']!=value['map_id']:raise ValueError('Instance map differs from location')
    if value['phase'] not in ('loading','active','complete'):raise ValueError('Invalid local instance phase')
    if type(value['session']) is not str or len(value['session'])>128:raise ValueError('Invalid instance session')
    if type(value['hp']) is not dict or len(value['hp'])>512:raise ValueError('Instance monster count exceeded')
    for key,hp in value['hp'].items():
        if type(key) is not str or not key.isascii() or not key.isdecimal() or str(int(key))!=key or not 0<int(key)<2**64:raise ValueError('Invalid saved monster RID')
        if type(hp) is not list or len(hp)!=2 or any(type(v) is not int for v in hp) or not 0<=hp[0]<=hp[1]<2**31:raise ValueError('Invalid saved monster HP')
    if type(value['dead']) is not list or len(value['dead'])>512 or len(set(value['dead']))!=len(value['dead']) or any(type(v) is not int or not 0<v<2**64 for v in value['dead']):raise ValueError('Invalid defeated instance units')
    if type(value['casts']) is not list or len(value['casts'])>256 or any(type(v) is not str or len(v)>128 for v in value['casts']):raise ValueError('Invalid instance cast receipts')
    if 'mechanics'in value:
        if source_version<25:raise ValueError('旧Store版本不能预带阿筑机制字段')
        if actor is None or player_hp is None:raise ValueError('阿筑机制校验需要原Store角色与HP')
        from native_dungeon_azhu_state import validate as validate_azhu
        validate_azhu(value['mechanics'],value,actor=actor,player_hp=player_hp)

def location(value):
    if type(value) is not dict or set(value)!={'map_id','x','y','z','layer','direction'}:raise ValueError('Invalid saved map location')
    for key in ('map_id','x','y','z','layer'):
        if type(value[key]) is not int or not -2**31<=value[key]<2**31:raise ValueError('Invalid saved map '+key)
    if value['map_id']<=0 or not 0<=value['layer']<=255:raise ValueError('Invalid saved map/layer')
    if type(value['direction']) not in (int,float) or not math.isfinite(value['direction']):raise ValueError('Invalid saved map direction')
    return value

def validate(progress,*,actor=None,player_hp=None,source_version=25):
    if type(progress) is not dict or not {'location','pending','history'}<=set(progress) or set(progress)-{'location','pending','history','instance','entries','dungeons'}:raise ValueError('Invalid travel progress')
    if 'dungeons' in progress:
        from dungeon_journal import validate as validate_dungeons
        validate_dungeons(progress['dungeons'])
    instance(progress.get('instance'),actor=actor,player_hp=player_hp,source_version=source_version)
    entries=progress.get('entries',{})
    if type(entries) is not dict or len(entries)>256:raise ValueError('Invalid instance period count')
    for key,count in entries.items():
        if type(key) is not str or not re.fullmatch(r'[1-9][0-9]{0,9}:\d{4}-W\d{2}',key) or type(count) is not int or not 0<=count<2**31:raise ValueError('Invalid local instance entry count')
    if progress['location'] is not None:location(progress['location'])
    if type(progress['history']) is not dict or len(progress['history'])>256:raise ValueError('Invalid travel history')
    for key,status in progress['history'].items():
        if type(key) is not str or len(key)!=64 or any(c not in '0123456789abcdef' for c in key) or status not in ('complete','refunded'):
            raise ValueError('Invalid travel receipt')
    pending=progress['pending']
    if pending is None:return
    base={'token','origin','target','costs','teleport_id','skip_cd'}
    if type(pending) is not dict or not base<=set(pending) or set(pending)-base-{'scope','previous_instance','entry_key'}:raise ValueError('Invalid pending travel')
    if pending.get('entry_key') is not None and (pending.get('scope')!='instance_enter' or type(pending['entry_key']) is not str or not re.fullmatch(r'[1-9][0-9]{0,9}:\d{4}-W\d{2}',pending['entry_key'])):raise ValueError('Invalid pending entry period')
    if pending.get('scope','world') not in ('world','instance_enter','instance_exit'):raise ValueError('Invalid transition scope')
    instance(pending.get('previous_instance'),actor=actor,player_hp=player_hp,source_version=source_version)
    if type(pending['token']) is not str or len(pending['token'])!=64 or any(c not in '0123456789abcdef' for c in pending['token']):raise ValueError('Invalid pending travel identity')
    location(pending['origin']);location(pending['target'])
    if type(pending['costs']) is not dict or set(pending['costs'])-{'bound_silver','silver'}:raise ValueError('Invalid reserved travel currency')
    for amount in pending['costs'].values():
        if type(amount) is not int or not 0<=amount<=2**63-1:raise ValueError('Invalid reserved travel amount')
    if type(pending['teleport_id']) is not int or not 0<=pending['teleport_id']<2**31 or type(pending['skip_cd']) is not int or pending['skip_cd']!=0:raise ValueError('Invalid pending original travel point')
    if pending.get('scope','world')=='world' and not pending['teleport_id']:raise ValueError('Missing original travel point')

def migrate_progress(progress,source_version,*,actor,player_hp):
    if type(source_version)is not int or not 2<=source_version<=27:raise ValueError('Invalid travel source version')
    validate(progress,actor=actor,player_hp=player_hp,source_version=source_version)
    return copy.deepcopy(progress)


def receipt(progress,token,status):
    progress['history'][token]=status
    while len(progress['history'])>256:del progress['history'][next(iter(progress['history']))]
