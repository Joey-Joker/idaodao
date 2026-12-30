"""受当前角色场景约束的原空间条件查询；不授予施法或生成权限。"""
import copy,math,struct,uuid
from fashion_spatial_skills import SPECS
from fashion_panda_resources import ROOT as PANDA
from fashion_fish_skills import ROOT as FISH
from fashion_pendant_resources import FUZHAO, SPELLS as PENDANTS
from fashion_yulun_resources import ROOT as YULUN
from fashion_bonfire_resources import ROOT as BONFIRE
from fashion_jiujiule import ROOT as JIUJIULE
from fashion_fold_cloud_resources import ROOT as FOLD_CLOUD, PROPS as FOLD_PROPS, RHINO, RHINO_CHECKS
from fashion_picnic import ROOT as PICNIC, PROPS as PICNIC_PROPS
from fashion_dance_mat import ROOT as DANCE_MAT
from fashion_multi_interact import MAHJONG_TABLE, ROOTS as MULTI_ROOTS, TEETERBOARD_MODES
from fashion_duck_dance import SPELLS as DUCK_DANCE
from fashion_lotus_aircraft import ROOT as LOTUS
from fashion_shangwan import SNOWBALL_START
from fashion_xiangsi import ROOT as XIANGSI
from fashion_carp import ROOT as CARP
from fashion_knights import CALLS as SUMMON_ONLY_SKILLS
from fashion_truth_feather import ROOT as TRUTH_FEATHER
from fashion_sword_duet import ROOT as SWORD,CYLINDER as SWORD_CYLINDER
from fashion_youyu_protocol import DUET_CHILDREN,FENGXIE,YESHANGHAI,QIANYUAN,SONG,WANGFANHUA,player
from fashion_yeshanghai import CYLINDER as YESHANGHAI_CYLINDER
import fashion_shuangfei as shuangfei
from fashion_dual_idle import CYLINDERS as DUAL_IDLE_CYLINDERS

FASHION_GROUND_SKILLS = (frozenset((PANDA, *PENDANTS, FISH, XIANGSI, CARP, *FOLD_PROPS, *PICNIC_PROPS)) | MULTI_ROOTS | SUMMON_ONLY_SKILLS) - {FUZHAO, TRUTH_FEATHER}
WENXIN_GROUND_SKILLS = frozenset((202207143, 202207148))
GROUND_SKILLS = FASHION_GROUND_SKILLS | WENXIN_GROUND_SKILLS | RHINO_CHECKS
SELF_SUMMON_SKILLS = frozenset((YULUN, BONFIRE, JIUJIULE, FOLD_CLOUD, RHINO, PICNIC, LOTUS, TRUTH_FEATHER)) | DUCK_DANCE
SUMMON_PREDICATE_SKILLS = (FASHION_GROUND_SKILLS - {DANCE_MAT, MAHJONG_TABLE} - TEETERBOARD_MODES) | RHINO_CHECKS | {BONFIRE, FOLD_CLOUD, RHINO, PICNIC, TRUTH_FEATHER}
TARGET_CYLINDERS = {SWORD:SWORD_CYLINDER,SONG:('90','0','0.4','0'),QIANYUAN:('100','200','0.4','0'),
                    WANGFANHUA:SWORD_CYLINDER,shuangfei.ROOT:shuangfei.CYLINDER,**DUAL_IDLE_CYLINDERS,
                    **dict.fromkeys(DUET_CHILDREN[FENGXIE]|{FENGXIE},('350','200','0.2','0')),
                    **dict.fromkeys(DUET_CHILDREN[YESHANGHAI]|{YESHANGHAI},YESHANGHAI_CYLINDER)}
TARGET_SKILLS = frozenset(TARGET_CYLINDERS)


class FashionPlacementBridge:
    def __init__(self,terrain):
        self.terrain=terrain;self.waiting={};self.results={}

    def _current(self,job):
        return (self.terrain.context==job['scope']and self.terrain.sender is job['sender']
            and self.terrain.sender is not None)

    def request(self,scene,actor,map_id,skill,physical_position,*,target_actor=None):
        scope=self.terrain._context(scene,actor,map_id)
        if type(skill)is not int or skill not in(GROUND_SKILLS|SPECS.keys()|SELF_SUMMON_SKILLS|TARGET_SKILLS|{SNOWBALL_START}):
            raise ValueError('Unsupported original placement skill')
        if skill in TARGET_SKILLS:
            if player(target_actor)==actor:raise ValueError('Original duet placement requires another player')
        elif target_actor is not None:
            raise ValueError('Original placement skill has no player target')
        if(type(physical_position)not in(list,tuple)or len(physical_position)!=3
            or any(type(v)not in(int,float)or not math.isfinite(v)or abs(v)>2**31-1 for v in physical_position)):
            raise ValueError('Original placement physical XYZ required')
        point=list(struct.unpack('<3f',struct.pack('<3f',*physical_position)))
        if any(abs(v)>2**31-1 for v in point):raise ValueError('Original float32 placement XYZ range')
        request_id=uuid.uuid4().hex;payload=dict(scope,request_id=request_id,skill_id=skill,position=point)
        if target_actor is not None:payload['target_actor']=str(target_actor)
        with self.terrain.lock:
            for key,job in list(self.waiting.items()):
                if self.terrain.clock()>=job['deadline']or not self._current(job):
                    self.waiting.pop(key);self.results.pop(key,None)
            if self.terrain.context!=scope or self.terrain.sender is None or len(self.waiting)>=16:return None
            sender=self.terrain.sender
            self.waiting[request_id]=dict(scope=scope,sender=sender,deadline=self.terrain.clock()+3,payload=payload)
        try:sender(dict(type='fashion_placement_query',payload=copy.deepcopy(payload)))
        except Exception:
            with self.terrain.lock:self.waiting.pop(request_id,None)
            return None
        return request_id

    def receive(self,payload):
        if type(payload)is not dict or payload.get('kind')!='fashion_placement_result':return False
        if(type(payload.get('request_id'))is not str or type(payload.get('map_id'))is not int
            or type(payload.get('skill_id'))is not int or type(payload.get('position'))is not list
            or len(payload['position'])!=3 or any(type(v)not in(int,float)or not math.isfinite(v)for v in payload['position'])):return False
        with self.terrain.lock:
            job=self.waiting.get(payload.get('request_id'))
            if job is None or not self._current(job)or self.terrain.clock()>=job['deadline']:return False
            if any(payload.get(k)!=v for k,v in job['payload'].items()):return False
            if type(payload.get('known'))is not bool:return False
            if payload['known']:
                skill=payload['skill_id'];summon=payload.get('summon_ok')
                cylinder=payload.get('cylinder_ok')
                if skill in SUMMON_ONLY_SKILLS:
                    if 'cylinder_ok' not in payload or cylinder is not None:return False
                elif type(cylinder)is not bool:return False
                if skill in SUMMON_PREDICATE_SKILLS:
                    if type(summon)is not bool:return False
                elif summon is not None:return False
                if skill not in GROUND_SKILLS and (type(payload.get('sample_sequence'))is not int
                                                  or not 0<payload['sample_sequence']<2**53):return False
            elif (any(payload.get(k)is not None for k in('cylinder_ok','summon_ok'))
                or type(payload.get('reason'))is not str or not 1<=len(payload['reason'])<=192):return False
            if payload['request_id']in self.results:return False
            self.results[payload['request_id']]=(self.terrain.clock(),copy.deepcopy(payload))
        return True

    def take(self,request_id):
        with self.terrain.lock:
            job=self.waiting.get(request_id)
            if job is None:return None
            current=self._current(job);expired=self.terrain.clock()>=job['deadline']
            observed=self.results.pop(request_id,None)
            if not current or expired:
                self.waiting.pop(request_id)
                return dict(job['payload'],known=False,cylinder_ok=None,summon_ok=None,
                    reason='placement source changed'if not current else'placement query timeout')
            if observed is not None:
                self.waiting.pop(request_id)
                if self.terrain.clock()-observed[0]>.4:
                    return dict(job['payload'],known=False,cylinder_ok=None,summon_ok=None,reason='placement observation stale')
                return observed[1]
            return None

    def cancel(self,request_id):
        with self.terrain.lock:
            self.waiting.pop(request_id,None)
            self.results.pop(request_id,None)


def build_hook():
    from pathlib import Path
    folder=Path(__file__).resolve().parent/'static/npc'
    return (folder/'fashion_placement_query.js').read_text(encoding='utf8')+'\n'+(folder/'fashion_placement_bridge.js').read_text(encoding='utf8')
