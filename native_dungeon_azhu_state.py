"""阿筑单Store持久状态；不复制首领HP、角色资源或奖励。"""
from pathlib import Path
import copy,hashlib,json,math,re
from functools import lru_cache

HERE=Path(__file__).resolve().parent
STATE_KEYS=set('generation epoch serial elapsed started closed reason paused position sample_sequence dp broken_until next_mark next_cue wave_index cycle marks flowers fans gold tokens flights stacks stacks_until use_after receipts ground'.split())
WAVE_OFFSETS=tuple(offset+wave*2000 for offset in(0,14000,28000)for wave in range(6))


@lru_cache(maxsize=1)
def geometry():
    return json.loads((HERE/'static/dungeons/reference_mechanics/azhu.json').read_bytes())['proposal']['geometry']


def fields(value,keys,label):
    if type(value)is not dict or set(value)!=set(keys):raise ValueError('阿筑持久字段不符：'+label)


def integer(value,low,high,label):
    if type(value)is not int or not low<=value<=high:raise ValueError('阿筑持久整数不符：'+label)


def number(value,low,high,label):
    if type(value)not in(int,float)or not math.isfinite(value)or not low<=value<=high:raise ValueError('阿筑持久数值不符：'+label)


def point(value,label):
    if type(value)is not list or len(value)!=4:raise ValueError('阿筑持久坐标不符：'+label)
    for n in value[:3]:number(n,-2**31,2**31-1,label)
    integer(value[3],0,255,label+'层')


def initial(ground,position,*,generation):
    return dict(version=2,kind='langke_azhu',boss_id=1,state=dict(
        generation=generation,epoch=0,serial=0,elapsed=0,started=False,closed=False,reason=None,paused=False,
        position=list(position),sample_sequence=0,dp=20000,broken_until=0,
        next_mark=20000,next_cue=60000,wave_index=0,cycle=-1,
        marks=[],flowers=[],fans=[],gold=[],tokens=[],flights=[],stacks=0,stacks_until=0,use_after=0,
        receipts=[],ground=copy.deepcopy(ground)))


def validate(mechanics,instance,*,player_hp,actor):
    if mechanics.get('kind')=='langke_azhu_member':
        from native_azhu_party_receiver import validate_saved
        return validate_saved(mechanics,instance,actor=actor,player_hp=player_hp)
    fields(mechanics,('version','kind','boss_id','state'),'外壳')
    if(type(mechanics['version'])is not int or mechanics['version']not in(1,2,3) or mechanics['kind']!='langke_azhu'
       or type(mechanics['boss_id'])is not int or mechanics['boss_id']!=1 or instance['map_id']not in(11617,11618)):
        raise ValueError('阿筑持久状态不属于支持的地图/首领/版本')
    s=mechanics['state'];legacy=mechanics['version']==1
    party=mechanics['version']==3
    fields(s,STATE_KEYS-{'started'}if legacy else STATE_KEYS|({'party_last_actor'}if party else set())|({'party_gold'}if party and 'party_gold'in s else set()),'状态')
    if party:
        from native_azhu_party_gold import validate_claims
        validate_claims(s)
    if party and s['party_last_actor']is not None:integer(s['party_last_actor'],1,2**64-1,'轮换末位')
    if type(s['generation'])is not str or re.fullmatch('[0-9a-f]{32}',s['generation'])is None:raise ValueError('阿筑generation不符')
    for key in('epoch','serial','sample_sequence','wave_index','stacks'):integer(s[key],0,2**53-1,key)
    integer(s['cycle'],-1,2**53-1,'cycle');integer(s['dp'],0,20000,'dp')
    for key in('elapsed','broken_until','next_mark','next_cue','stacks_until','use_after'):number(s[key],0,2**53-1,key)
    for key in(('closed','paused')if legacy else('closed','paused','started')):
        if type(s[key])is not bool:raise ValueError('阿筑状态布尔不符：'+key)
    if not legacy and not s['started']and(s['elapsed']or any(s[key]for key in('marks','flowers','fans','gold','tokens','flights'))):
        raise ValueError('阿筑尚未实际开战，不能推进机制时钟或危险实体')
    if s['reason']not in(None,'boss-death','player-death','exit'):raise ValueError('阿筑终止原因不符')
    if s['closed']!=(s['reason']is not None):raise ValueError('阿筑终止标记与原因不符')
    if s['cycle']!=((s['wave_index']-1)//18 if s['wave_index']else -1):raise ValueError('阿筑舞段游标不连续')
    elapsed=s['elapsed']
    for key,first,period in(('next_mark',20000,30000),('next_cue',60000,100000)):
        expected=first+max(0,math.floor((elapsed-first)/period)+1)*period
        # 边界来袭致死可先于该时刻点名；闭场不补算未发生的事件。
        if s[key]!=expected and not(s['closed']and s[key]==elapsed and elapsed>=first and(elapsed-first)%period==0):
            raise ValueError('阿筑固定事件游标与已提交时间不符：'+key)
    if elapsed<65000:expected_waves=0
    else:
        cycle,within=divmod(elapsed-65000,100000)
        expected_waves=int(cycle)*18+sum(offset<=within for offset in WAVE_OFFSETS)
    if s['wave_index']!=expected_waves:raise ValueError('阿筑舞段游标与已提交时间不符')
    point(s['position'],'玩家位置');g=s['ground'];fields(g,('center','lanterns','paths'),'地面')
    point(g['center'],'中心')
    if type(g['lanterns'])is not list or len(g['lanterns'])!=4:raise ValueError('阿筑四灯柱不完整')
    for p in g['lanterns']:point(p,'灯柱')
    if type(g['paths'])is not list or len(g['paths'])!=12:raise ValueError('阿筑第三舞六对路径不完整')
    groups={str(n):0 for n in range(90012,90018)}
    for p in g['paths']:
        fields(p,('flock','point'),'第三舞路径');point(p['point'],'第三舞路径')
        if type(p['flock'])is not str or p['flock']not in groups:raise ValueError('阿筑未知扇阵路径')
        groups[p['flock']]+=1
    if set(groups.values())!={2}:raise ValueError('阿筑扇阵路径未成对')
    original=geometry()[str(instance['map_id'])]
    if(g['center'][:2]!=[original['center']['x'],original['center']['y']]
       or[p[:2]for p in g['lanterns']]!=[[p['x'],p['y']]for p in original['lanterns']]
       or[(p['flock'],p['point'][:2])for p in g['paths']]!=[(p['attributes']['FlockID'],[p['x'],p['y']])for p in original['third_dance_path_candidates']]):
        raise ValueError('阿筑地面XY与本图原始配置不符')
    boss_actor=(2<<48)|int.from_bytes(hashlib.sha256(f'offline-boss:{instance["id"]}:1'.encode()).digest()[:6],'big')
    maximum=20000000 if instance['map_id']==11617 else 30000000
    if str(boss_actor)not in instance['hp']or instance['hp'][str(boss_actor)][1]!=maximum:raise ValueError('阿筑缺少原首领HP池')
    if s['reason']=='boss-death':
        if instance['hp'][str(boss_actor)][0]!=0 or boss_actor not in instance['dead']:raise ValueError('阿筑终杀与原HP/dead不一致')
    elif instance['hp'][str(boss_actor)][0]==0 or boss_actor in instance['dead']:raise ValueError('阿筑未终止但原首领已死')
    if s['reason']=='player-death'and player_hp!=0:raise ValueError('阿筑死亡机制与玩家HP不一致')
    if not s['closed']and player_hp<=0:raise ValueError('阿筑玩家死亡未封存机制')
    count=(2 if instance['map_id']==11617 else 4)if party else 1
    caps={'marks':count,'flowers':3*count,'fans':32,'gold':4,'tokens':4,'flights':4}
    ids=set()
    for key,cap in caps.items():
        rows=s[key]
        if type(rows)is not list or len(rows)>cap:raise ValueError('阿筑危险实体数量不符：'+key)
        if s['closed']and rows:raise ValueError('阿筑终止后仍有危险实体')
        for row in rows:
            if type(row)is not dict or type(row.get('id'))is not str or not row['id'].startswith(s['generation']+':')or len(row['id'])>160:
                raise ValueError('阿筑实体不属于本generation')
            if row['id']in ids:raise ValueError('阿筑实体/token重复')
            ids.add(row['id'])
            if key=='marks':
                keys=('id','target','due','map_id','lease_token','scene','epoch')if party else('id','target','due')
                fields(row,keys,key);integer(row['target'],1,2**64-1,'mark target');number(row['due'],s['elapsed'],s['elapsed']+5000,'mark due')
                if party:
                    if row['map_id']!=instance['map_id']:raise ValueError('多人点名地图不符')
                    for name in('lease_token','scene'):
                        if type(row[name])is not str or re.fullmatch('[0-9a-f]{32}',row[name])is None:raise ValueError('多人点名来源身份不符')
                    integer(row['epoch'],1,2**53-1,'mark epoch')
                elif row['target']!=actor:raise ValueError('阿筑点名不属于当前角色')
                if row['due']<=elapsed:raise ValueError('阿筑点名已到期但未处理')
            elif key=='flowers':
                fields(row,('id','center','landed','until','next_tick'),key);point(row['center'],'花璇')
                number(row['landed'],0,s['elapsed'],'flower landed')
                if row['until']!=row['landed']+90000:raise ValueError('阿筑花璇寿命不符')
                number(row['next_tick'],s['elapsed'],row['until'],'flower next tick')
                if row['next_tick']<=row['landed']or(row['next_tick']-row['landed'])%100:raise ValueError('阿筑花璇100ms游标不符')
                if row['until']<=elapsed or row['next_tick']!=row['landed']+(math.floor((elapsed-row['landed'])/100)+1)*100:
                    raise ValueError('阿筑花璇下一tick与已提交时间不符')
            elif key=='fans':
                fields(row,('id','kind','origin','velocity','radius','born','until','hit'),key);point(row['origin'],'飞扇起点')
                if row['kind']not in('spring','summer','third')or type(row['hit'])is not bool:raise ValueError('阿筑飞扇类型不符')
                if type(row['velocity'])is not list or len(row['velocity'])!=2:raise ValueError('阿筑飞扇速度不符')
                for n in row['velocity']:number(n,-1000,1000,'fan velocity')
                if row['radius']!=(180 if row['kind']=='summer'else 90):raise ValueError('阿筑飞扇半径不符')
                number(row['born'],0,s['elapsed'],'fan born');number(row['until'],s['elapsed'],row['born']+6000,'fan until')
                if row['until']<=max(row['born'],elapsed):raise ValueError('阿筑飞扇寿命不符')
            elif key in('gold','tokens'):
                fields(row,('id','cycle','position'),key);point(row['position'],'金扇')
                if type(row['cycle'])is not int or row['cycle']!=s['cycle']:raise ValueError('阿筑金扇轮次不符')
            else:
                fields(row,('id','due'),key);number(row['due'],s['elapsed'],s['elapsed']+1000,'flight due')
                if row['due']<=elapsed:raise ValueError('阿筑金扇飞行已到期但未处理')
            if key in('gold','tokens','flights'):
                if s['cycle']<0 or re.fullmatch(s['generation']+':'+str(s['cycle'])+r':gold:[0-3]',row['id'])is None:
                    raise ValueError('阿筑金扇不属于本轮四个原掉落槽')
    if sum(len(s[key])for key in('gold','tokens','flights'))>4:raise ValueError('阿筑同轮金扇总数超过4')
    if s['paused']and s['marks']:raise ValueError('阿筑暂停后未落地圈必须取消')
    if s['closed']and(s['stacks']or s['stacks_until']):raise ValueError('阿筑终止未清易伤')
    if(s['stacks']==0 and s['stacks_until']!=0)or(s['stacks']>0 and not elapsed<s['stacks_until']<=elapsed+5000):
        raise ValueError('阿筑易伤层数与5秒期限不符')
    receipts=s['receipts']
    if(type(receipts)is not list or len(receipts)>256 or any(type(v)is not str or not 1<=len(v)<=160 for v in receipts)
       or len(set(receipts))!=len(receipts)):raise ValueError('阿筑交互去重窗口不符')


