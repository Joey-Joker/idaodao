"""Explicitly executed, bounded10298 Boss-intro preview. Never normal combat.

No restart, process attach, Frida injection, game input or character-save write.
Only the existing owned Portal executes one-use preview/defeat requests and an
optional fixed Feique cast through normal Skills. Native
log feedback proves camera/control/position paths; model rendering is UNVERIFIED.
Without --execute this script performs no I/O with the live session.
"""
from pathlib import Path
from urllib.parse import urlsplit
import argparse,copy,hashlib,http.cookiejar,json,math,os,re,tempfile,time,urllib.request,uuid
from open_dungeon_portal import read_owned_portal,NoRedirect,_unique
from native_dungeon_preview_geometry import is_final_landing,FINAL_STANDOFF_CM

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
ACTOR=281475032260659;MAP=10298;STAGE_SECONDS=40;TOTAL_SECONDS=150
MAX_STAGE_WAYPOINTS=16;RETURN_RESERVE_SECONDS=5
DEFEAT_GRACE_SECONDS=.75
FEIQUE=17104001;FEIQUE_LANDING=17104301;FEIQUE_WAIT_SECONDS=5
OBSERVED_BLOOD_CLOTH_WATER_Z=7065.10009765625
WATER_PROJECTION_EVIDENCE=dict(
    report='static/dungeons/blood_cloth_intro_preview_20261101_155021.json',
    sha256='4ea97f1e5f569401c28a7656d870f7e3f42b156b72b7df45fc1224ee8d60cd1f',
    session='c75548029c114aa5947ede6d9b41fa11',
    visual_observation='Root observed SKY output near2144,973 with actor at blue surface/cliff;image was not saved and has no file/hash.',
    scope='Observed native height at one partial10298 landing;not recovered game water mechanics.')
STORE=HERE/f'role_inventory_{ACTOR}.mall.json'
EVIDENCE_KINDS={'instance_scene_ready','dungeon_boss_spawned','dungeon_intro_offered',
 'dungeon_intro_original_dispatched','dungeon_intro_started','dungeon_intro_finished',
 'dungeon_intro_birth_visual','dungeon_user_requested_debug_defeat',
 'dungeon_debug_current_preview_requested','dungeon_debug_next_preview_requested',
 'dungeon_debug_preview_position_failed','dungeon_portal_rejected','handler_error','control_error','server_error'}
EVIDENCE_KINDS.update({'dungeon_debug_feique_cast_dispatched','dungeon_debug_feique_cast_result',
 'dungeon_player_hit','dungeon_hit_rejected','dungeon_followup_scheduled','dungeon_followup_cancelled'})

def payload(record):
    row=record['event']
    return row.get('payload',{}) if record['source']=='hook' and row.get('type')=='send' else row

def validate_scope(state,doc,*,dead_count=0,instance=None):
    """Pure current-role/private-run check. Exact saved dead RIDs, not UI text."""
    from travel_state import validate
    from native_dungeon_runtime import actor_id
    if type(dead_count)is not int or dead_count not in (0,1,2,3):raise ValueError('预览击败计数无效')
    if type(state)is not dict or state.get('actor')!=str(ACTOR) or state.get('active')is not True or state.get('loading')is not False:
        raise ValueError('固定角色当前未就绪，或正在切图')
    if not re.fullmatch('[0-9a-f]{32}',str(state.get('scene',''))):raise ValueError('当前scene无效')
    if type(doc)is not dict or doc.get('schema')!='tianya-offline-purchases' or doc.get('actor_id')!=ACTOR:raise ValueError('所属角色Store身份不匹配')
    travel=doc.get('travel');validate(travel)
    if travel.get('pending')is not None:raise ValueError('已有场景切换尚未完成')
    ctx=travel.get('instance')
    if state.get('in_instance')is False:
        if ctx is not None:raise ValueError('Portal与Store私有图状态不一致')
        if dead_count:raise ValueError('预览途中已离开话本')
        return None
    if state.get('in_instance')is not True or not ctx or state.get('map_id')!=MAP or ctx['map_id']!=MAP:
        raise ValueError('只允许公共地图或血衣楼10298，不切换其他私图')
    if state.get('instance')!=str(ctx['id']) or ctx['phase']!=('complete' if dead_count==3 else 'active') or ctx['session']!=state.get('nonce'):
        raise ValueError('当前私有实例身份或阶段变化')
    if instance is not None and ctx['id']!=instance:raise ValueError('私有实例已替换')
    expected=[actor_id(ctx['id'],i) for i in range(1,dead_count+1)]
    if ctx['dead']!=expected:raise ValueError('只允许新0/3实例按序预览，不接管已有进度')
    run=(travel.get('dungeons')or{}).get('runs',{}).get(str(ctx['id']))
    if dead_count==3 and not isinstance(run,dict):raise ValueError('通关必须有完整持久化记录')
    if run and (run.get('map_id')!=MAP or run.get('dead')!=list(range(1,dead_count+1)) or run.get('complete')is not (dead_count==3)):
        raise ValueError('所属实例的持久化击败记录不一致')
    return copy.deepcopy(ctx)

def read_store():
    if STORE.resolve().parent!=HERE.resolve():raise ValueError('Store路径越界')
    with STORE.open('rb') as stream:raw=stream.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:raise ValueError('角色Store过长')
    return json.loads(raw,object_pairs_hook=_unique)

def validate_encounter(encounter,instance,row):
    from native_dungeon_runtime import actor_id
    if type(encounter)is not dict or encounter.get('boss_id')!=row['boss_id'] or encounter.get('actor')!=str(actor_id(instance,row['boss_id'])):
        raise ValueError('当前首领原始身份不匹配')
    hp=encounter.get('hp')
    if type(hp)is not list or len(hp)!=2 or any(type(v)is not int for v in hp) or not 0<hp[0]<=hp[1] or hp[1]!=row['max_hp']:
        raise ValueError('当前首领血量或原始上限不匹配')
    return encounter

def select_session(info,records):
    """Only records already validated by offline_prototype.load_record."""
    rows=[(path,r) for path,r in records if r.get('state')=='running' and
          (r.get('owner')or{}).get('pid')==info['pid'] and
          Path(r.get('root','')).resolve()==ROOT.resolve() and
          Path((r.get('game')or{}).get('exe','')).resolve()==(ROOT/'XVersion/WuXia_Client_dx12.exe').resolve()]
    if len(rows)!=1:raise ValueError('不能唯一匹配Portal所属strict session')
    path,r=rows[0]
    if not re.fullmatch('[0-9a-f]{32}',r.get('token','')):raise ValueError('strict session token无效')
    return path,r

class SessionGuard:
    def __init__(self,info):
        import offline_prototype as owned
        self.owned=owned;rows=[]
        for path in owned.session_paths():
            try:rows.append((path,owned.load_record(path)))
            except (OSError,ValueError,RuntimeError,KeyError):continue
        self.path,self.record=select_session(info,rows);self.info=info
        self.token=self.record['token'];self.paths={s:owned.RUNS/(self.token+'.'+s+'.jsonl') for s in ('server','hook')}
        self.verify()
    def verify(self):
        r=self.owned.load_record(self.path)
        if r.get('state')!='running' or any(r.get(k)!=self.record.get(k) for k in ('token','owner','game','root')):
            raise ValueError('所属会话结束或进程身份变化')
        for field in ('owner','game'):
            h=self.owned.owned_handle(r[field])
            if not h:raise ValueError('所属进程已退出或PID被复用')
            self.owned.close(h)
        return r

class PortalClient:
    def __init__(self,url,info,deadline):
        self.info=info;self.deadline=deadline;self.stage_deadline=deadline;self.netloc=urlsplit(url).netloc;self.origin='http://'+self.netloc
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),NoRedirect())
        with self.opener.open(urllib.request.Request(url,headers={'Host':self.netloc}),timeout=self.timeout()) as r:body=r.read(128001)
        m=re.search(rb'const csrf="([0-9a-f]{64})";',body)
        if len(body)>128000 or not m:raise ValueError('当前Portal页面/CSRF无效')
        self.headers={'Host':self.netloc,'Origin':self.origin,'Content-Type':'application/json','X-CSRF-Token':m[1].decode()}
    def timeout(self):
        left=min(self.deadline,self.stage_deadline)-time.monotonic()
        if left<=0:raise TimeoutError('当前阶段40秒或总预览150秒时限已到')
        return min(3.,left)
    def post(self,path,data):
        if path not in ('/api/state','/api/command'):raise ValueError('固定Portal API路径')
        request=urllib.request.Request(self.origin+path,data=json.dumps(data).encode(),method='POST',headers=self.headers)
        with self.opener.open(request,timeout=self.timeout()) as r:raw=r.read(512001)
        if len(raw)>512000:raise ValueError('Portal响应过长')
        result=json.loads(raw,object_pairs_hook=_unique)
        if type(result)is not dict:raise ValueError('Portal响应格式无效')
        return result
    def state(self):
        state=self.post('/api/state',{})
        if any(state.get(k)!=self.info[k] for k in ('owner_lease','nonce','actor')) or state.get('actor')!=str(ACTOR):
            raise ValueError('Portal所属角色或lease变化')
        return state
    def command(self,action,state,**extra):
        cid=uuid.uuid4().hex;cmd={k:state[k] for k in ('owner_lease','nonce','actor','scene','revision')}
        cmd.update(action=action,command_id=cid,**extra);response=self.post('/api/command',cmd)
        if response.get('error'):raise ValueError(response['error'])
        return cid

class LogTail:
    def __init__(self,path,source):
        self.path=path;self.source=source;stat=path.stat();self.identity=(stat.st_dev,stat.st_ino)
        self.offset=stat.st_size;self.initial_offset=self.offset;self.hasher=hashlib.sha256();self.buffer=b'';self.buffer_start=self.offset
        with path.open('rb') as stream:
            if self.offset:stream.seek(self.offset-1)
            self.skip_partial=bool(self.offset and stream.read(1)!=b'\n')
    def poll(self):
        stat=self.path.stat()
        if (stat.st_dev,stat.st_ino)!=self.identity or stat.st_size<self.offset:raise ValueError('所属日志被截断或替换')
        with self.path.open('rb') as stream:stream.seek(self.offset);raw=stream.read(4*1024*1024)
        self.offset+=len(raw);self.hasher.update(raw);self.buffer+=raw;out=[]
        while b'\n'in self.buffer:
            line,self.buffer=self.buffer.split(b'\n',1);start=self.buffer_start;self.buffer_start+=len(line)+1
            if self.skip_partial:self.skip_partial=False;continue
            if not line:continue
            if len(line)>3*1024*1024:raise ValueError('单条日志过长')
            out.append(dict(source=self.source,offset=start,fresh=True,received_monotonic=time.monotonic(),event=json.loads(line)))
        if len(self.buffer)>3*1024*1024:raise ValueError('日志尾部不完整或过长')
        return out

def history(path,source):
    """Bounded old proof for existing Boss1 only; never a fresh-position proof."""
    size=path.stat().st_size;start=max(0,size-32*1024*1024);out=[]
    with path.open('rb') as stream:
        stream.seek(start)
        if start:stream.readline();start=stream.tell()
        while True:
            offset=stream.tell();line=stream.readline(3*1024*1024+1)
            if not line:break
            if len(line)>3*1024*1024:raise ValueError('历史单条日志过长')
            try:row=json.loads(line)
            except ValueError:continue
            item=dict(source=source,offset=offset,fresh=False,event=row);p=payload(item)
            if p.get('kind') in EVIDENCE_KINDS or p.get('kind')=='boss_intro_camera_result':out.append(item)
    return out

def matches_sample(record,*,instance_scene,target,xy_tolerance=100,z_tolerance=100,now=None):
    p=payload(record)
    if not record.get('fresh') or record['source']!='hook' or p.get('kind')!='npc_player_sample':return False
    if (p.get('actor'),p.get('map_id'),p.get('scene'))!=(str(ACTOR),MAP,instance_scene):return False
    if now is not None and not 0<=now-record.get('received_monotonic',-1e30)<=1:return False
    v=p.get('physical_position');wire=p.get('position');factor=p.get('z_factor')
    if type(v)is not list or len(v)!=3 or any(type(x)not in(int,float) or not math.isfinite(x) for x in v):return False
    if type(factor)is not int or factor not in (1,2) or type(wire)is not list or len(wire)!=4:return False
    if wire!=[math.trunc(v[0]),math.trunc(v[1]),math.trunc(v[2]/factor),0]:return False
    return math.hypot(v[0]-target[0],v[1]-target[1])<=xy_tolerance and abs(v[2]-target[2])<=z_tolerance

def latest_sample(records,*,scene,target=None,after_offset=0,now=None):
    """Fresh raw native XYZ only,not a movement reply or cached Portal value."""
    for item in reversed(records):
        p=payload(item);point=p.get('physical_position')
        if type(item.get('offset'))is not int or item['offset']<after_offset:continue
        if item['source']!='hook' or p.get('kind')!='npc_player_sample' or (p.get('actor'),p.get('map_id'),p.get('scene'))!=(str(ACTOR),MAP,scene):continue
        if type(point)is not list or len(point)!=3:return None
        expected=target if target is not None else [*point,0]
        return item if matches_sample(item,instance_scene=scene,target=expected,now=now) else None
    return None

def observed_water_projection(records,row,requested,*,map_id,scene,final,after_offset,now):
    """Narrow measured10298 partial-stage2/3 surface,never final Boss height.

    Keep the original queried ground separate. This certifies current native
    landing observations only;it does not infer a general water/navigation rule.
    """
    if (type(map_id)is not int or map_id!=MAP or final is not False or type(row.get('boss_id'))is not int or row['boss_id'] not in (2,3) or
            type(requested)is not list or len(requested)!=4 or any(type(v)is not int for v in requested) or requested[3]!=0 or
            requested[2]>=OBSERVED_BLOOD_CLOTH_WATER_Z or type(now)not in(int,float) or not math.isfinite(now)):
        return None
    owned=[e for e in records if e.get('fresh') and e['source']=='hook' and type(e.get('offset'))is int and e['offset']>=after_offset and
        payload(e).get('kind')=='npc_player_sample' and (payload(e).get('actor'),payload(e).get('map_id'),payload(e).get('scene'))==(str(ACTOR),MAP,scene)]
    if len(owned)<3:return None
    samples=owned[-3:];times=[e.get('received_monotonic') for e in samples]
    if (any(type(t)not in(int,float) or not math.isfinite(t) for t in times) or
            not times[0]<times[1]<times[2] or times[2]-times[0]<.4 or not 0<=now-times[2]<=1 or
            not samples[0]['offset']<samples[1]['offset']<samples[2]['offset']):return None
    surface=[requested[0],requested[1],OBSERVED_BLOOD_CLOTH_WATER_Z,requested[3]]
    if not all(matches_sample(e,instance_scene=scene,target=surface,xy_tolerance=100,z_tolerance=30) for e in samples):return None
    points=[payload(e)['physical_position'] for e in samples];zs=[v[2] for v in points]
    if min(zs)<=requested[2] or max(zs)-min(zs)>30 or any(math.dist(a[:2],b[:2])>100 for a in points for b in points):return None
    actual=[*points[-1],payload(samples[-1])['position'][3]]
    return dict(landing_kind='observed_native_water_projection',position_sample=samples[-1],raw_samples=copy.deepcopy(samples),
        target=copy.deepcopy(requested),source_ground_target=copy.deepcopy(requested),observed_target=actual,
        projection_evidence=copy.deepcopy(WATER_PROJECTION_EVIDENCE),sample_span_seconds=times[-1]-times[0],z_range_cm=max(zs)-min(zs))

def waypoint_landing(records,row,requested,*,map_id,scene,final,after_offset,now):
    """Ordinary exact-ground check first;only the explicit measured case differs."""
    if type(map_id)is not int or map_id!=MAP:return None
    sample=latest_sample(records,scene=scene,target=requested,after_offset=after_offset,now=now)
    if sample:
        actual=[*payload(sample)['physical_position'],payload(sample)['position'][3]]
        return dict(landing_kind='strict_native_ground',position_sample=sample,raw_samples=[copy.deepcopy(sample)],
            target=copy.deepcopy(requested),source_ground_target=copy.deepcopy(requested),observed_target=actual)
    return observed_water_projection(records,row,requested,map_id=map_id,scene=scene,final=final,after_offset=after_offset,now=now)

def preview_requests(records,instance,boss_id):
    return [e for e in records if e.get('fresh') and e['source']=='server' and
        payload(e).get('kind') in ('dungeon_debug_current_preview_requested','dungeon_debug_next_preview_requested') and
        type(payload(e).get('instance'))is int and payload(e).get('instance')==instance and
        type(payload(e).get('boss_id'))is int and payload(e).get('boss_id')==boss_id and payload(e).get('map_id')==MAP]

def validate_waypoint(record,row,*,instance,scene,previous=None):
    """Only server-derived bounded points toward this original Boss are used.

    Commands never contain coordinates. Tolerances allow integer rounding and
    up to1m native sampling drift around an already confirmed previous point.
    """
    if record not in preview_requests([record],instance,row['boss_id']):raise ValueError('预览落点缺少本实例原服务端请求证据')
    p=payload(record);target=p.get('position')
    if (type(target)is not list or len(target)!=4 or any(type(v)is not int or not -2**31<=v<2**31 for v in target[:3]) or
            type(target[3])is not int or target[3]!=row['position']['layer']):raise ValueError('预览落点原生XYZ或层无效')
    if 'actor'in p and p['actor']!=ACTOR:raise ValueError('预览落点所属角色已变化')
    end=(row['position']['x'],row['position']['y']);final=is_final_landing(target[:2],end)
    remaining=math.dist(target[:2],end)
    if not final and remaining<4998:raise ValueError('部分落点必须保留至少50米首领距离')
    if previous is not None:
        if not matches_sample(previous,instance_scene=scene,target=[*payload(previous).get('physical_position',[]),0]):raise ValueError('上个落点没有同scope原生位置证据')
        start=payload(previous)['physical_position'][:2];distance=math.dist(start,end);step=math.dist(start,target[:2])
        if final:
            if distance>12100 or step>12100:raise ValueError('超过120米不能直接要求最终取景点')
        else:
            if not 0<step<=8100 or remaining>=distance-1:raise ValueError('部分落点超过80米或未向原首领前进')
        dx,dy=end[0]-start[0],end[1]-start[1]
        cross=abs((target[0]-start[0])*dy-(target[1]-start[1])*dx)/max(distance,1)
        if cross>100:raise ValueError('预览落点偏离原首领方向')
        along=((target[0]-start[0])*dx+(target[1]-start[1])*dy)/max(distance,1)
        if final and not -1<=along<=distance+1:raise ValueError('最终取景点必须留在角色与首领之间')
    return copy.deepcopy(target),final

def intro_begun(records,instance,boss_id):
    return any(e['source']=='server' and payload(e).get('instance')==instance and payload(e).get('boss_id')==boss_id and
        ((payload(e).get('kind')=='dungeon_intro_offered' and payload(e).get('mode') in ('original','adapted')) or
         payload(e).get('kind') in ('dungeon_intro_original_dispatched','dungeon_intro_started','dungeon_intro_finished')) for e in records)

def intro_proof(records,instance,scene,boss_id,*,fresh_only=True):
    """Exact original handshake or labeled adapted start/stop; never render."""
    server={};native={};birth={}
    for item in records:
        if fresh_only and not item.get('fresh'):continue
        p=payload(item);kind=p.get('kind')
        if item['source']=='server' and p.get('instance')==instance and p.get('boss_id')==boss_id:
            if kind=='dungeon_intro_finished' and p.get('reason')!='completed':raise ValueError('登场中断：'+str(p.get('reason')))
            if kind in ('dungeon_intro_offered','dungeon_intro_original_dispatched','dungeon_intro_started','dungeon_intro_finished'):server[kind]=item
            if kind=='dungeon_intro_birth_visual' and p.get('root_skill')==75130:birth[p.get('index')]=item
        if item['source']=='hook' and kind=='boss_intro_camera_result' and (p.get('actor'),str(p.get('instance')),p.get('map_id'),p.get('scene'),p.get('boss_id'))==(str(ACTOR),str(instance),MAP,scene,boss_id):
            if p.get('status') in ('failed',):raise ValueError('原生镜头播放失败：'+str(p.get('reason')))
            if p.get('status') in ('prepared','started','stopped'):native[p['status']]=item
    required=('dungeon_intro_offered','dungeon_intro_started','dungeon_intro_finished')
    if not all(k in server for k in required) or not all(k in native for k in ('started','stopped')):return None
    mode=payload(server['dungeon_intro_offered']).get('mode')
    if mode not in ('original','adapted'):raise ValueError('10298要求原镜头或明确的原Target离线适配，不接受fallback')
    if mode=='original':
        if 'prepared'not in native or 'dungeon_intro_original_dispatched'not in server:return None
        if payload(native['prepared']).get('token')!=payload(native['started']).get('token'):raise ValueError('原生镜头token不一致')
        if native['prepared']['offset']>=native['started']['offset']:raise ValueError('原生镜头握手顺序无效')
    else:
        if 'prepared'in native or 'dungeon_intro_original_dispatched'in server:raise ValueError('适配镜头不能混用prepared或138D原镜头派发证据')
        if payload(native['started']).get('reason')!='offline_original_target_without_near':raise ValueError('适配镜头缺少精确原Target无Near离线规则证明')
    if type(payload(native['started']).get('token'))is not int or payload(native['started'])['token']<=0:raise ValueError('原生镜头token无效')
    if payload(native['stopped']).get('token')!=payload(native['started']).get('token'):raise ValueError('原生镜头清理token不一致')
    if 'native_scope_unavailable'in payload(native['stopped']).get('reason',''):raise ValueError('原生镜头未确认拥有并清理')
    if native['started']['offset']>=native['stopped']['offset']:raise ValueError('原生镜头清理顺序无效')
    if boss_id==2 and set(birth)!={0,1}:return None
    return dict(server=list(server.values()),native=list(native.values()),birth=list(birth.values()),mode=mode)

def feique_hit_proof(records,state,doc,*,instance,scene,boss_actor,baseline_hp,grant_id,after_offset,now):
    """Fresh owned normal-pipeline landing + Portal/saved HP; never infer a hit.

    Portal omits an HP0 encounter. That sole case requires the exact complete
    three-death journal and saved HP0, rather than inventing a Portal HP field.
    """
    ctx=(doc.get('travel')or{}).get('instance')or{}
    count=len(ctx.get('dead',[]));validate_scope(state,doc,dead_count=count,instance=instance)
    if count not in (2,3) or state.get('scene')!=scene:raise ValueError('飞雀验证不属于第三位首领同一场景')
    if type(baseline_hp)is not list or len(baseline_hp)!=2 or not 0<baseline_hp[0]<=baseline_hp[1]:raise ValueError('飞雀施放前血量无效')
    owned=[e for e in records if e.get('fresh') and e['source']=='server']
    dispatched=[e for e in owned if payload(e).get('kind')=='dungeon_debug_feique_cast_dispatched' and
        all(payload(e).get(k)==v for k,v in dict(grant_id=grant_id,actor=ACTOR,map_id=MAP,boss_id=3,
            boss_actor=boss_actor,instance=instance,scene=scene,spell_id=FEIQUE).items())]
    if len(dispatched)!=1:return None
    flow=payload(dispatched[0]).get('request_flow')
    if type(flow)is not int or not 1<=flow<=65535:raise ValueError('飞雀请求flow无效')
    accepted=[e for e in owned if payload(e).get('kind')=='dungeon_debug_feique_cast_result' and
        payload(e).get('grant_id')==grant_id and payload(e).get('request_flow')==flow and payload(e).get('accepted')is True]
    scheduled=[e for e in owned if payload(e).get('kind')=='dungeon_followup_scheduled' and
        payload(e).get('spell')==FEIQUE and payload(e).get('child')==FEIQUE_LANDING and payload(e).get('flow')==flow]
    if not accepted or not scheduled:return None
    hits=[e for e in owned if payload(e).get('kind')=='dungeon_player_hit' and
        payload(e).get('instance')==instance and payload(e).get('spell')==FEIQUE and payload(e).get('resolved')==FEIQUE_LANDING and
        payload(e).get('stage',3)==3 and type(payload(e).get('damage'))is int and payload(e)['damage']>0 and
        e['offset']>dispatched[0]['offset']]
    if not hits:return None
    hit=hits[-1];hp=payload(hit).get('hp');saved=ctx.get('hp',{}).get(str(boss_actor))
    if type(hp)is not list or len(hp)!=2 or any(type(v)is not int for v in hp) or hp[1]!=baseline_hp[1] or not 0<=hp[0]<baseline_hp[0]:return None
    if saved!=hp:return None
    encounter=state.get('encounter')
    if hp[0]>0:
        if count!=2 or not encounter or encounter.get('boss_id')!=3 or encounter.get('actor')!=str(boss_actor) or encounter.get('hp')!=hp:return None
    elif count!=3 or encounter is not None:return None
    sample=latest_sample(records,scene=scene,after_offset=after_offset,now=now)
    if not sample or sample.get('received_monotonic',-1)<hit.get('received_monotonic',math.inf):return None
    return dict(hit=hit,dispatch=dispatched[0],accepted=accepted[-1],scheduled=scheduled[-1],position_sample=sample,
        baseline_hp=baseline_hp,saved_hp=hp,portal_encounter=copy.deepcopy(encounter),killed=hp[0]==0,
        portal_hp_proof='live_encounter_hp' if hp[0]>0 else 'encounter_absent_exact_complete_journal_and_saved_zero',
        debug_initiated=True,keyboard_validation=False,normal_combat_validation=False)

def write_grant(parent,schema,fields):
    """Append fresh scoped grant, preserving every existing authorization."""
    names={'one-use-local-dungeon-preview':'dungeon_preview_authorizations.json',
        'one-use-local-dungeon-defeat':'dungeon_debug_authorizations.json',
        'one-use-local-dungeon-feique-cast':'dungeon_feique_cast_authorizations.json'}
    if schema not in names:raise ValueError('固定一次性授权schema')
    if parent.resolve()!=HERE.resolve():raise ValueError('授权目录必须为当前角色Store父目录')
    name=names[schema]
    path=parent/name
    if path.resolve().parent!=parent.resolve():raise ValueError('授权文件路径越界')
    data=dict(schema=schema,grants=[])
    if path.exists():
        with path.open('rb') as stream:raw=stream.read(32769)
        if len(raw)>32768:raise ValueError('现有授权文件过长')
        data=json.loads(raw,object_pairs_hook=_unique)
        if type(data)is not dict or data.get('schema')!=schema or type(data.get('grants'))is not list or any(type(g)is not dict for g in data['grants']):raise ValueError('现有授权文件格式无效，不覆盖')
    if len(data['grants'])>=128:raise ValueError('授权记录已满，不丢弃旧授权')
    gid=uuid.uuid4().hex;grant=dict(id=gid,**fields,expires=time.time()+600);data['grants'].append(grant)
    raw=json.dumps(data,ensure_ascii=False,indent=2).encode()
    if len(raw)>32768:raise ValueError('追加授权会超出原读取上限')
    fd,tmp=tempfile.mkstemp(prefix='.'+name+'.',suffix='.tmp',dir=parent)
    try:
        with os.fdopen(fd,'wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return gid

class Runner:
    def __init__(self,*,leave=True,feique=False):
        self.started=time.monotonic();self.deadline=self.started+TOTAL_SECONDS;self.work_deadline=self.deadline-RETURN_RESERVE_SECONDS;self.leave=leave;self.feique=feique
        url,info=read_owned_portal()
        if info['actor']!=str(ACTOR):raise ValueError('当前Portal不是固定预览角色')
        self.guard=SessionGuard(info);self.portal=PortalClient(url,info,self.deadline)
        self.tails={s:LogTail(p,s) for s,p in self.guard.paths.items()};self.events=[]
        self.old=[e for s,p in self.guard.paths.items() for e in history(p,s)]
        self.report=dict(status='running',actor=ACTOR,map_id=MAP,session=self.guard.token,
            owner_pid=info['pid'],normal_combat_validation=False,normal_travel_validation=False,
            feique_requested=feique,debug_initiated=feique,keyboard_validation=False,
            model_render_verified=False,max_waypoints_per_stage=MAX_STAGE_WAYPOINTS,return_reserve_seconds=RETURN_RESERVE_SECONDS,
            preview_final_standoff_cm=FINAL_STANDOFF_CM,
            evidence=[],stages=[],commands=[],log_paths={k:str(v) for k,v in self.guard.paths.items()})
        self.instance=None;self.scene=None
    def say(self,text):print(text,flush=True)
    def collect(self):
        self.guard.verify()
        if time.monotonic()>=self.deadline:raise TimeoutError('总预览超过150秒')
        for tail in self.tails.values():
            for item in tail.poll():
                p=payload(item)
                if p.get('kind') in EVIDENCE_KINDS or p.get('kind') in ('boss_intro_camera_result','npc_player_sample'):self.events.append(item)
                if p.get('kind') in ('handler_error','control_error','server_error'):raise ValueError('所属会话出现错误：'+str(p.get('error',p.get('kind'))))
                if p.get('kind')=='dungeon_debug_preview_position_failed' and p.get('instance')==self.instance:
                    raise ValueError('下一位定位失败；保留已击败结果，停止后续击杀')
    def wait(self,label,predicate,deadline):
        self.portal.stage_deadline=min(deadline,self.deadline)
        self.say(label)
        while time.monotonic()<min(deadline,self.deadline):
            self.collect();result=predicate()
            if result:return result
            time.sleep(min(.15,max(0,min(deadline,self.deadline)-time.monotonic())))
        raise TimeoutError(label+'，等待超时；停止后续击杀')
    def state_context(self,dead_count):
        state=self.portal.state();ctx=validate_scope(state,read_store(),dead_count=dead_count,instance=self.instance)
        if not ctx:raise ValueError('预览途中已离开私图')
        if self.scene is not None and state['scene']!=self.scene:raise ValueError('同一话本的原生scene变化')
        return state,ctx
    def send(self,action,state,deadline,**extra):
        self.portal.stage_deadline=min(deadline,self.deadline)
        self.guard.verify();cid=self.portal.command(action,state,**extra);self.report['commands'].append(dict(action=action,command_id=cid,**extra))
        def accepted():
            s=self.portal.state();last=s.get('last_result')or{}
            if last.get('command_id')!=cid:return False
            if last.get('status')!='executed':raise ValueError(last.get('message','Portal拒绝指令'))
            return s
        return self.wait('等待Portal执行 '+action,accepted,deadline)
    def preview_ready(self,row,deadline,stage_start,*,at_target=None):
        def ready():
            state,_=self.state_context(row['boss_id']-1)
            if intro_begun(self.events[stage_start:],self.instance,row['boss_id']):raise ValueError('原登场已开始，停止额外定位请求')
            preview=state.get('preview_encounter')
            sample=latest_sample(self.events,scene=self.scene,target=at_target,now=time.monotonic())
            return (state,sample) if preview and preview.get('boss_id')==row['boss_id'] and sample else False
        return self.wait('等待当前首领阶段及新native位置允许下一步预览',ready,deadline)
    def request_preview(self,row,state,deadline,stage_start):
        if intro_begun(self.events[stage_start:],self.instance,row['boss_id']):raise ValueError('原登场已开始，停止额外定位请求')
        marker=len(self.events)
        gid=write_grant(STORE.parent,'one-use-local-dungeon-preview',dict(actor=ACTOR,map_id=MAP,boss_id=row['boss_id'],instance=self.instance,scene=self.scene))
        self.send('preview',state,deadline,instance=str(self.instance),boss_id=row['boss_id'],grant_id=gid)
        return marker
    def approach(self,row,deadline,stage_start,*,initial_marker=None,previous=None):
        """One confirmed native waypoint per fresh one-use preview grant."""
        if initial_marker is None:
            state,previous=self.preview_ready(row,deadline,stage_start)
            marker=self.request_preview(row,state,deadline,stage_start)
        else:marker=initial_marker
        waypoints=[]
        for step in range(MAX_STAGE_WAYPOINTS):
            waiting=dict(key=None,floor=0)
            def arrived():
                state,_=self.state_context(row['boss_id']-1)
                requests=preview_requests(self.events[marker:],self.instance,row['boss_id'])
                if not requests:return False
                request=requests[-1];key=(request['source'],request['offset'])
                target,final=validate_waypoint(request,row,instance=self.instance,scene=self.scene,previous=previous)
                if waiting['key']!=key:
                    waiting.update(key=key,floor=max([0,*[e['offset']+1 for e in self.events if e['source']=='hook']]))
                landed=waypoint_landing(self.events,row,target,map_id=MAP,scene=self.scene,final=final,after_offset=waiting['floor'],now=time.monotonic())
                if landed:return dict(landed,request=request,final=final),state
                return False
            waypoint,state=self.wait(f'等待第{row["boss_id"]}位第{step+1}个原生落点确认',arrived,deadline)
            waypoints.append(waypoint)
            if waypoint['final']:return waypoint['target'],waypoints
            if intro_begun(self.events[stage_start:],self.instance,row['boss_id']):raise ValueError('尚未到原出生点但登场已开始，停止后续定位和击败')
            if step+1>=MAX_STAGE_WAYPOINTS:raise ValueError('本阶段超过16个预览落点，停止后续击败')
            state,previous=self.preview_ready(row,deadline,stage_start,at_target=waypoint['observed_target'])
            marker=self.request_preview(row,state,deadline,stage_start)
        raise ValueError('本阶段预览落点上限已到')
    def wait_defeat_grace(self,row,proof,deadline,*,legacy=False):
        """Allow the controller's0.6s release guard to expire before one grant.

        Receipt time is from this runner's fresh server-log tail,not remote
        timestamps. Legacy completion evidence receives a new0.75s wait.
        """
        now=time.monotonic()
        if legacy:release=now+DEFEAT_GRACE_SECONDS
        else:
            finishes=[e for e in proof.get('server',[]) if e.get('fresh') and e['source']=='server' and
                payload(e).get('kind')=='dungeon_intro_finished' and payload(e).get('instance')==self.instance and
                payload(e).get('boss_id')==row['boss_id'] and payload(e).get('reason')=='completed']
            times=[e.get('received_monotonic') for e in finishes]
            if not times or any(type(t)not in(int,float) or not math.isfinite(t) or t>now for t in times):raise ValueError('缺少本次原镜头完成的有效接收时间')
            release=max(times)+DEFEAT_GRACE_SECONDS
        def ready():
            state,_=self.state_context(row['boss_id']-1)
            validate_encounter(state.get('encounter'),self.instance,row)
            return state if time.monotonic()>=release else False
        return self.wait('等待登场镜头结束后的0.75秒宽限，再申请单次调试动作',ready,deadline)
    def cast_feique_once(self,row,proof,deadline):
        """One grant, one Portal cast, no retries even on ordinary rejection."""
        if row['boss_id']!=3:raise ValueError('飞雀验证只允许第三位首领')
        state=self.wait_defeat_grace(row,proof,deadline)
        baseline=copy.deepcopy(state['encounter']['hp']);boss_actor=int(state['encounter']['actor'])
        marker=len(self.events);floor=max([0,*[e['offset']+1 for e in self.events if e['source']=='hook']])
        gid=write_grant(STORE.parent,'one-use-local-dungeon-feique-cast',dict(actor=ACTOR,map_id=MAP,boss_id=3,
            boss_actor=boss_actor,instance=self.instance,scene=self.scene))
        result=self.report['feique_cast']=dict(status='requested',grant_id=gid,boss_actor=boss_actor,baseline_hp=baseline,
            spell_id=FEIQUE,expected_landing_skill=FEIQUE_LANDING,
            debug_initiated=True,keyboard_validation=False,normal_combat_validation=False,attempts=1)
        try:
            self.send('cast',state,deadline,instance=str(self.instance),boss_actor=str(boss_actor),boss_id=3,grant_id=gid)
            def landed():
                self.guard.verify();state=self.portal.state();doc=read_store()
                return feique_hit_proof(self.events[marker:],state,doc,instance=self.instance,scene=self.scene,
                    boss_actor=boss_actor,baseline_hp=baseline,grant_id=gid,after_offset=floor,now=time.monotonic())
            hit=self.wait('等待单次飞雀真实17104301伤害、持久HP下降及新native样本',landed,min(deadline,time.monotonic()+FEIQUE_WAIT_SECONDS))
            result.update(status='hit_verified',proof=hit)
            return 3 if hit['killed'] else 2
        except Exception as error:
            result.update(status='not_verified',error=str(error),retried=False,
                diagnostics=[e for e in self.events[marker:] if e['source']=='server' and payload(e).get('kind') in (
                    'dungeon_debug_feique_cast_dispatched','dungeon_debug_feique_cast_result','dungeon_hit_rejected',
                    'dungeon_followup_scheduled','dungeon_followup_cancelled','dungeon_portal_rejected')])
            raise
    def return_origin(self,deadline):
        self.portal.stage_deadline=min(deadline,self.deadline);self.guard.verify();state=self.portal.state();doc=read_store()
        ctx=doc['travel'].get('instance')
        if ctx is None:
            if state.get('active')is True and state.get('loading')is False and state.get('in_instance')is False and state.get('map_id')==self.origin:return state
            raise ValueError('当前已不属于原私图，不能继续导航退出')
        count=len(ctx.get('dead',[]))
        if count not in (0,1,2,3):raise ValueError('退出时进度不属于本次三首领预览')
        validate_scope(state,doc,dead_count=count,instance=self.instance)
        if state.get('scene')!=self.scene:raise ValueError('退出时scene已变化')
        self.send('leave',state,deadline)
        def returned():
            s=self.portal.state();d=read_store()
            return s if s.get('active')is True and s.get('loading')is False and s.get('in_instance')is False and s.get('map_id')==self.origin and d['travel'].get('instance')is None and d['travel'].get('pending')is None else False
        return self.wait('等待Portal返回原公共场景',returned,deadline)
    def failure_return(self):
        if not self.leave:return
        try:
            if time.monotonic()>=self.deadline:raise TimeoutError('总150秒已到，不再发送任何导航指令')
            if self.instance is None:
                self.portal.stage_deadline=min(self.deadline,time.monotonic()+RETURN_RESERVE_SECONDS)
                self.guard.verify();state=self.portal.state();ctx=validate_scope(state,read_store())
                if ctx is None:return
                self.instance=ctx['id'];self.scene=state['scene'];self.origin=ctx['origin']['map_id']
            self.return_origin(min(self.deadline,time.monotonic()+RETURN_RESERVE_SECONDS))
            self.report['returned_to_origin']=True
        except Exception as error:self.report['failure_return_error']=str(error)
    def run(self):
        from native_all_dungeon_content import content
        rows=content(MAP)['bosses'];state=self.portal.state();ctx=validate_scope(state,read_store())
        if ctx is None:
            deadline=min(self.work_deadline,time.monotonic()+STAGE_SECONDS);self.send('enter',state,deadline,map_id=MAP)
            def entered():
                s=self.portal.state()
                if s.get('loading') or not s.get('active') or not s.get('in_instance'):return False
                c=validate_scope(s,read_store())
                proof=next((e for e in self.events if e['source']=='server' and payload(e).get('kind')=='instance_scene_ready' and payload(e).get('instance')==c['id'] and payload(e).get('map_id')==MAP and payload(e).get('actor')==ACTOR),None)
                return (s,c) if proof else False
            state,ctx=self.wait('等待10298原D47场景就绪',entered,deadline)
        self.instance=ctx['id'];self.scene=state['scene'];self.origin=ctx['origin']['map_id']
        self.report.update(instance=self.instance,scene=self.scene,origin_map=self.origin)
        stage_start=len(self.events);existing=state.get('encounter')
        old_proof=intro_proof(self.old,self.instance,self.scene,1,fresh_only=False) if existing and existing.get('boss_id')==1 else None
        legacy=old_proof is not None
        if legacy:raise ValueError('首镜头已完成的旧实例须重新进入，不能当作本次5米取景验证')
        first_deadline=min(self.work_deadline,time.monotonic()+STAGE_SECONDS)
        next_marker=None;previous=None
        for boss_id in (1,2,3):
            deadline=first_deadline if boss_id==1 else min(self.work_deadline,time.monotonic()+STAGE_SECONDS)
            self.portal.stage_deadline=deadline;row=rows[boss_id-1]
            if legacy and boss_id==1:final_target=None;waypoints=[]
            else:final_target,waypoints=self.approach(row,deadline,stage_start,initial_marker=next_marker,previous=previous)
            def complete():
                s,c=self.state_context(boss_id-1);records=self.events[stage_start:]
                proof=old_proof if boss_id==1 and legacy else intro_proof(records,self.instance,self.scene,boss_id)
                if not proof:return False
                target=copy.deepcopy(final_target)
                if legacy and boss_id==1:
                    spawned=[e for e in self.old if e['source']=='server' and payload(e).get('kind')=='dungeon_boss_spawned' and payload(e).get('instance')==self.instance and payload(e).get('stage')==1 and str(payload(e).get('actor'))==existing.get('actor')]
                    samples=[e for e in records if e['source']=='hook' and payload(e).get('kind')=='npc_player_sample']
                    if spawned and samples:
                        pos=payload(spawned[-1])['position'];factor=payload(samples[-1]).get('z_factor');target=[pos[0],pos[1],pos[2]*factor,pos[3]] if factor in(1,2) else None
                if not target or not is_final_landing(target[:2],(row['position']['x'],row['position']['y'])):return False
                sample=latest_sample(records,scene=self.scene,target=target,now=time.monotonic())
                encounter=s.get('encounter')
                if not sample or not encounter or encounter.get('boss_id')!=boss_id:return False
                validate_encounter(encounter,self.instance,row)
                return dict(boss_id=boss_id,name=row['name'],proof=proof,position_sample=sample,target=target,waypoints=copy.deepcopy(waypoints),legacy_existing_intro=bool(legacy and boss_id==1)),s
            result,state=self.wait(f'等待第{boss_id}位{row["name"]}：登场镜头完成及新native XYZ',complete,deadline)
            self.report['stages'].append(result)
            self.say(f'第{boss_id}位{result["proof"]["mode"]}镜头与新native位置已确认；模型render未验证。')
            if boss_id==3:
                final_count=self.cast_feique_once(row,result['proof'],deadline) if self.feique else 2
                break
            # Only these two explicit debug grants defeat; never auto-kill3.
            self.wait_defeat_grace(row,result['proof'],deadline,legacy=result['legacy_existing_intro'])
            stage_start=len(self.events);next_marker=stage_start;previous=result['position_sample'];state,ctx=self.state_context(boss_id-1)
            validate_encounter(state.get('encounter'),self.instance,row)
            gid=write_grant(STORE.parent,'one-use-local-dungeon-defeat',dict(actor=ACTOR,map_id=MAP,boss_id=boss_id,
                instance=self.instance,scene=self.scene,boss_actor=int(state['encounter']['actor']),preview_next=True))
            self.send('defeat',state,deadline,instance=str(self.instance),boss_actor=state['encounter']['actor'],boss_id=boss_id,grant_id=gid)
        self.state_context(final_count)
        if self.leave:
            self.return_origin(min(self.deadline,time.monotonic()+STAGE_SECONDS))
        self.report.update(status='complete',returned_to_origin=self.leave,elapsed=time.monotonic()-self.started)
        return self.report

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--execute',action='store_true');parser.add_argument('--stay',action='store_true',help='成功后保留在第三位首领场景')
    parser.add_argument('--feique',action='store_true',help='第三位登场后通过普通Skills流程只测试一次固定飞雀；不代表键盘或普通战斗验证')
    args=parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(executed=False,required='--execute',actor=ACTOR,map_id=MAP,total_seconds=TOTAL_SECONDS,
            max_waypoints_per_stage=MAX_STAGE_WAYPOINTS,stages=['bounded partial preview Boss1','debug defeat1+first next step,then fresh current previews','debug defeat2+first next step,then fresh current previews','observe Boss3','Portal leave unless --stay'],
            feique_requested=args.feique,debug_initiated=args.feique,keyboard_validation=False,
            normal_combat_validation=False,model_render_verified=False),ensure_ascii=False));return 0
    runner=None;report=dict(status='failed',actor=ACTOR,map_id=MAP,feique_requested=args.feique,
        debug_initiated=args.feique,keyboard_validation=False,normal_combat_validation=False,model_render_verified=False)
    try:
        runner=Runner(leave=not args.stay,feique=args.feique);report=runner.run();code=0
    except Exception as error:
        if runner:report=runner.report
        report.update(status='failed',error=str(error),stopped_before_further_defeats=True);print('停止预览：'+str(error),flush=True);code=1
        if runner:runner.failure_return()
    if runner:
        report['evidence']=runner.events;report['elapsed']=time.monotonic()-runner.started
        report['log_ranges']={s:dict(path=str(t.path),start=t.initial_offset,end=t.offset,
                                   sha256=t.hasher.hexdigest(),fresh=True) for s,t in runner.tails.items()}
    stamp=time.strftime('%Y%m%d_%H%M%S');out=HERE/'static/dungeons'/f'blood_cloth_intro_preview_{stamp}.json'
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print('报告：'+str(out),flush=True)
    return code

if __name__=='__main__':raise SystemExit(main())
