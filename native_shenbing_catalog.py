"""Pure original-resource Shenbing quotes; no inventory, money or save writes.

The returned plan is uncommitted. Its caller must atomically charge materials
and both money sources, save target progress/history, then publish responses.
"""
import copy,json,math
from functools import lru_cache
from pathlib import Path
from shenbing_state import validate_progress,validate_command,I32_MAX

HERE=Path(__file__).resolve().parent
DEFAULT_CATALOG=HERE/'static/shenbing/catalog.json'
# Explicit offline reconstruction policy. Original UI gates are recovered;
# standalone CC/CA server fees are unavailable, so these local state changes
# charge no additional fee. C5/C7 still charge exact target-level resources.
ADVANCED_POLICY='offline-shenbing-advanced-v1'
SHENJIAN_ACTOR_LEVEL=140  # original GrowthOpenTable EGRT_SHENJIAN14
QLS_SHENBING_ID=15
QLS_INTERNAL_LEVEL=8     # second completed chapter, not second inner level
QLS_TOGGLE_COOLDOWN=60   # local policy matches original config fallback
REQUEST_MIDS={'activate_shenbing':0x76c1,'activate_zhiliao':0x76c3,
              'levelup_shenbing':0x76c5,'levelup_zhiliao':0x76c7,
              'toggle_qls':0x76ca,'enable_zhuhun':0x76cc}

class ShenbingQuoteError(ValueError):
    def __init__(self,code,**details):
        self.code=code;self.details=details
        super().__init__(code)

def _fail(code,**details):raise ShenbingQuoteError(code,**details)

class ShenbingCatalog:
    def __init__(self,data=None,*,path=None):
        self.data=copy.deepcopy(data) if data is not None else json.loads(Path(path or DEFAULT_CATALOG).read_text(encoding='utf-8'))
        if self.data.get('schema')!='original-shenbing-resources':_fail('invalid_catalog')
        tables=self.data['tables']
        if data is None and path is None:
            overlay_path=HERE/'static/shenbing/dabei_shenjian_1223.json'
            if overlay_path.is_file():
                ov=json.loads(overlay_path.read_text(encoding='utf-8'))
                for k,upd in ov.get('sbl_updates',{}).items():
                    if k in tables['ShenbingLevelPttTable']:tables['ShenbingLevelPttTable'][k].update(upd)
                tables['ShenbingLevelPttTable'].update(ov.get('ShenbingLevelPttTable',{}))
                tables['ZhiliaoLevelPttTable'].update(ov.get('ZhiliaoLevelPttTable',{}))
        self.shenbing={int(k):v for k,v in tables['ShenbingPttTable'].items()}
        self.zhiliao={int(k):v for k,v in tables['ZhiliaoPttTable'].items()}
        self.levels=self._index(tables['ShenbingLevelPttTable'],'m_nShenbingId','m_nShenbingLevel')
        self.child_levels=self._index(tables['ZhiliaoLevelPttTable'],'m_nZhiliaoId','m_nZhiliaoLevel')
        self.parents={}
        for sid,row in self.shenbing.items():
            for zid in row['m_nZhiliaoIdArray']:
                if zid in self.parents or zid not in self.zhiliao:_fail('invalid_catalog',reason='ambiguous chapter parent')
                self.parents[zid]=sid

    @staticmethod
    def _index(rows,resource,level):
        result={}
        for row in rows.values():
            key=(row[resource],row[level])
            if key in result:_fail('invalid_catalog',reason='duplicate resource level')
            result[key]=row
        return result

    def _validate_known_progress(self,progress):
        try:validate_progress(progress)
        except (ValueError,TypeError,KeyError):_fail('invalid_progress')
        for sid,row in progress['rows'].items():
            if sid not in self.shenbing or (sid,row['level']) not in self.levels:_fail('invalid_progress',shenbing_id=sid)
            for zid,child in row['zhiliao'].items():
                if self.parents.get(zid)!=sid or (zid,child['level']) not in self.child_levels:_fail('invalid_progress',zhiliao_id=zid)

    @staticmethod
    def _wall_time(wall_now):
        if type(wall_now) not in (int,float) or not math.isfinite(wall_now) or not 0<=wall_now<=I32_MAX:_fail('invalid_wall_time')
        return math.floor(wall_now)

    @staticmethod
    def _actor_level(role,minimum):
        if type(role) is not dict or type(role.get('level')) is not int or not 1<=role['level']<=255:_fail('invalid_role')
        if role['level']<minimum:_fail('actor_level_required',required=minimum)

    @classmethod
    def _requirements(cls,role,row):
        cls._actor_level(role,row['m_nMinActorLevel'])
        # The current source has no nonzero prerequisites on supported basic
        # rows. Never invent quest/achievement completion or AND/OR rules.
        for field in ('dwAchvIdArray','dwQuestIdArray','m_nPlotIdArray','m_nEventIdArray'):
            values=row[field]
            if type(values) is not list or any(type(v) is not int for v in values):_fail('invalid_catalog',field=field)
            if any(v!=0 for v in values):_fail('unsupported_prerequisite',field=field,ids=list(values))

    @staticmethod
    def _costs(row):
        money2,money14=row['m_nMoney2Cost'],row['m_nMoney14Cost']
        ids,counts=row['dwCostItemIdArray'],row['m_nCostItemNumArray']
        if any(type(v) is not int or v<0 for v in (money2,money14)) or len(ids)!=len(counts):_fail('invalid_catalog',reason='invalid resource cost')
        combined={}
        for template,count in zip(ids,counts):
            if type(template) is not int or template<=0 or type(count) is not int or count<0:_fail('invalid_catalog',reason='invalid item cost')
            if count:combined[template]=combined.get(template,0)+count
        return dict(silver_total=money2,shenbing_soul=money14),[dict(template_id=k,count=v) for k,v in sorted(combined.items())]

    def _advanced_quote(self,role,progress,action,value,now):
        target=copy.deepcopy(progress)
        sid=value if action=='enable_zhuhun' else QLS_SHENBING_ID
        if sid not in self.shenbing:_fail('unknown_shenbing',shenbing_id=sid)
        owned=target['rows'].get(sid)
        if owned is None:_fail('shenbing_not_activated',shenbing_id=sid)
        if action=='enable_zhuhun':
            self._actor_level(role,SHENJIAN_ACTOR_LEVEL)
            if owned['zhuhun']:_fail('already_zhuhun',shenbing_id=sid)
            if owned['level']<16:_fail('shenbing_level_required',required=16,shenbing_id=sid)
            # This is presence only, matching2C8CE8C. Costs and chapter
            # thresholds of level17 belong to the subsequent upgrade.
            if (sid,17) not in self.levels:_fail('zhuhun_unavailable',shenbing_id=sid)
            owned['zhuhun']=1
            response=dict(action=action,resource_id=value,shenbing_id=sid,dst_level=owned['level'],enabled=1)
            flags=dict(zhuhun_enabled=1)
        else:
            row=self.levels.get((sid,QLS_INTERNAL_LEVEL))
            if row is None:_fail('invalid_catalog',reason='QLS level gate missing')
            self._requirements(role,row)
            if owned['level']<QLS_INTERNAL_LEVEL:_fail('shenbing_level_required',required=QLS_INTERNAL_LEVEL,shenbing_id=sid)
            # An already satisfied setting is idempotent and does not start
            # a fresh cooldown. This is an explicit local API policy.
            if target['qls_enabled']!=value:
                last=target['last_toggle']
                if last and now<last+QLS_TOGGLE_COOLDOWN:_fail('cooldown_active',ready_at=last+QLS_TOGGLE_COOLDOWN)
                target['qls_enabled']=value;target['last_toggle']=now
            response=dict(action=action,resource_id=value,shenbing_id=sid,enabled=target['qls_enabled'],timestamp=target['last_toggle'])
            flags=dict(qls_enabled=target['qls_enabled'])
        self._validate_known_progress(target)
        return dict(target=target,costs=dict(silver_total=0,shenbing_soul=0),materials=[],
                    granted_skills=[],granted_flags=flags,response=response,
                    source=dict(table='offline-reconstruction-policy',row_id=sid,policy=ADVANCED_POLICY))

    def quote(self,role,progress,request,wall_now):
        """Return target progress, exact costs/materials and response metadata.

        Accepts the decoded request, including its checked opcode. No caller
        object is mutated, and no balance/stock availability is assumed.
        """
        self._validate_known_progress(progress);now=self._wall_time(wall_now)
        if type(request) is not dict or set(request) not in ({'action','value'},{'mid','action','value'}):_fail('invalid_request')
        command={k:request[k] for k in ('action','value')}
        try:validate_command(command)
        except (ValueError,TypeError,KeyError):_fail('invalid_request')
        action,value=command['action'],command['value']
        if 'mid'in request and (type(request['mid']) is not int or request['mid']!=REQUEST_MIDS[action]):_fail('invalid_request')
        if action in ('toggle_qls','enable_zhuhun'):return self._advanced_quote(role,progress,action,value,now)
        target=copy.deepcopy(progress);rows=target['rows'];is_child=action.endswith('_zhiliao')
        if not is_child:
            sid=value
            if sid not in self.shenbing:_fail('unknown_shenbing',shenbing_id=sid)
            owned=rows.get(sid)
            if action=='activate_shenbing':
                if owned is not None:_fail('already_activated',shenbing_id=sid)
                level=0
            else:
                if owned is None:_fail('shenbing_not_activated',shenbing_id=sid)
                level=owned['level']+1
            row=self.levels.get((sid,level))
            if row is None:_fail('maximum_level',shenbing_id=sid)
            if level>16 and owned['zhuhun']!=1:_fail('zhuhun_required')
            if level>16:self._actor_level(role,SHENJIAN_ACTOR_LEVEL)
            self._requirements(role,row)
            required_count,required_level=row['m_nZhiliaoNum'],row['m_nZhiliaoLevel']
            if type(required_count) is not int or required_count<0 or type(required_level) is not int or required_level<0:_fail('invalid_catalog',reason='chapter requirement')
            if required_count:
                if not required_level:_fail('unsupported_prerequisite',field='chapter level')
                children=owned['zhiliao'] if owned else {}
                count=sum(children.get(zid,{}).get('level',0)>=required_level for zid in self.shenbing[sid]['m_nZhiliaoIdArray'])
                if count<required_count:_fail('chapter_levels_required',required_count=required_count,required_level=required_level)
            if owned is None:rows[sid]=dict(level=level,zhiliao={},zhuhun=0)
            else:owned['level']=level
            response=dict(action=action,resource_id=value,shenbing_id=sid,dst_level=level)
        else:
            zid=value;sid=self.parents.get(zid)
            if sid is None:_fail('unknown_zhiliao',zhiliao_id=zid)
            owned=rows.get(sid)
            if owned is None:_fail('shenbing_not_activated',shenbing_id=sid)
            child=owned['zhiliao'].get(zid)
            if action=='activate_zhiliao' and child is not None:_fail('already_activated',zhiliao_id=zid)
            # Native modern C7 is also the initial0->1 chapter activation path.
            level=child['level']+1 if child else 1
            row=self.child_levels.get((zid,level))
            if row is None:_fail('maximum_level',zhiliao_id=zid)
            if level>16 and owned['zhuhun']!=1:_fail('zhuhun_required')
            if level>16:self._actor_level(role,SHENJIAN_ACTOR_LEVEL)
            if child and child['timestamp']>now:_fail('cooldown_active',ready_at=child['timestamp'])
            self._requirements(role,row)
            cooldown=row['m_nLevelup_cd']
            if type(cooldown) is not int or cooldown<0 or now+cooldown>I32_MAX:_fail('invalid_catalog',reason='chapter cooldown')
            # Native timestamp is ready-at, not last-upgrade-at. All2256
            # currently loaded original rows have cooldown0, so produce0.
            timestamp=now+cooldown if cooldown else 0
            owned['zhiliao'][zid]=dict(level=level,timestamp=timestamp)
            response=dict(action=action,resource_id=value,shenbing_id=sid,zhiliao_id=zid,dst_level=level,levelup_timestamp=timestamp)
        costs,materials=self._costs(row)
        self._validate_known_progress(target)
        flags={name:copy.deepcopy(row[name]) for name in ('m_bIsAdvanceLevel','m_nRewardId','m_nFxItemId','m_bFxActive','m_nBuffBehaviorId','m_nSkillDecoIdArray') if name in row}
        return dict(target=target,costs=costs,materials=materials,granted_skills=list(row['m_nSkillIdArray']),
                    granted_flags=flags,response=response,source=dict(table='ZhiliaoLevelPttTable' if is_child else 'ShenbingLevelPttTable',row_id=row['m_nZhiliaoLevelId' if is_child else 'm_nShenbingLevelId']))

    def granted_skills(self,progress):
        """Exact current resource skill links, with no guessed stat formulas."""
        self._validate_known_progress(progress);skills=set()
        for sid,row in progress['rows'].items():
            skills.update(self.levels[sid,row['level']]['m_nSkillIdArray'])
            for zid,child in row['zhiliao'].items():skills.update(self.child_levels[zid,child['level']]['m_nSkillIdArray'])
        return sorted(skills)

    def snapshot_rows(self,progress):
        """Native absolute rows, with explicit untrained chapter level0.

        The original resource-cache constructor uses level-1 as an unknown
        sentinel. Omitting a chapter from76C9 preserves that sentinel and
        prevents the UI from finding next-level1 costs. These wire-only zero
        rows grant nothing and must never be written into durable progress.
        """
        from shenbing_protocol import ShenbingState,ZhiliaoState
        self._validate_known_progress(progress)
        result=[]
        for sid,row in sorted(progress['rows'].items()):
            children=[]
            for zid in self.shenbing[sid]['m_nZhiliaoIdArray']:
                child=row['zhiliao'].get(zid)
                children.append(ZhiliaoState(zid,child['level'] if child else 0,
                                              levelup_timestamp=child['timestamp'] if child else 0))
            result.append(ShenbingState(sid,row['level'],tuple(children),zhuhun_enabled=row['zhuhun']))
        return tuple(result)


@lru_cache(maxsize=1)
def default_catalog():
    """Share the original tables used to quote independent role progress."""
    return ShenbingCatalog()
