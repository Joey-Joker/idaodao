"""Read-only original identity resources. Row IDs are never identity enum IDs.

Enum provenance: native registration 4b686b8..4b688a8; ILT 4b66868.
All original columns remain available to the authoritative transaction owner.
"""
from pathlib import Path
import os
import re
import json
import xml.etree.ElementTree as ET

IDENTITY_ENUM = dict(zip(('NONE','YUE_LING','WEN_SHI','XUAN_YAN','BU_KUAI','SHI_JING',
    'SHANG_GU','LIE_HU','BIAO_SHI','YOU_XIA','SHA_SHOU','CHU_SHI'),range(12)))
IDENTITY_ENUM['HUNTING']=15
LEVEL_ENUM={'ILT_LOW':0,'ILT_MEDIUM':1,'ILT_HIGH':2}


def identity_id(value):
    if not isinstance(value,str) or not value.startswith('IDENTITY_TYPE_'):
        raise ValueError('original identity enum name required')
    try:return IDENTITY_ENUM[value[len('IDENTITY_TYPE_'):]]
    except KeyError:raise ValueError('unknown original identity enum') from None


def _rows(path):
    text=path.read_text(encoding='utf-8')
    tree=ET.fromstring(re.sub(r'\s+\[XlsProp\]="[^"]*"','',text))
    return [dict(e.attrib) for e in tree.iter('m_Items') if 'iID' in e.attrib or
            'iLevel' in e.attrib or 'enCfgType' in e.attrib or
            'nIdentityIndex' in e.attrib or 'nId' in e.attrib]


class IdentityCatalog:
    def __init__(self, root=None):
        base=(Path(root)/'analysis/codex_takeover' if root else Path(__file__).resolve().parent)
        self.base=base/'static/identity/resource_tables'
        def load(name):
            candidates=list(self.base.glob(name+'_*'))
            if len(candidates)!=1:raise ValueError('missing/ambiguous original '+name)
            return _rows(candidates[0])
        self.identities={identity_id(r['enIdentityType']):r for r in load('Data.Table.IdentityTable.JHCareerTable')}
        self.talents={}
        for row in load('Anonymous.IdentityTalentTable'):
            key=(identity_id(row['enIdentityType']),int(row['iTalentID']),int(row['iTalentLevel']))
            if key in self.talents:raise ValueError('duplicate original talent key')
            self.talents[key]=row
        self.levels={(identity_id(r['enIdentityType']),LEVEL_ENUM[r['enIdentityLevel']]):r for r in load('Anonymous.IdentityLevelTable')}
        self.exp={int(r['iLevel']):r for r in load('Anonymous.IdentityExpTable')}
        self.cost={int(r['nIdentityIndex']):r for r in load('Anonymous.IdentityCostTable')}
        self.config={r['enCfgType']:int(r['nCfgParam1']) for r in load('Anonymous.IdentityCfgTable')}
        self.reset=load('Anonymous.IdentityResetCfgTable')
        self.attribute_rules={r['enAttrType']:r for r in load('Anonymous.IdentityAttrTable')}
        enum=json.loads((self.base.parent/'attr_effect_enum.json').read_text(encoding='utf-8'))['values']
        self.attribute_indices={name:enum[name] for name in self.attribute_rules}
        # The compiler explicitly says iID has no semantics. Validate against
        # native registration instead of deriving protocol index from row ID.
        if len(self.attribute_indices)!=96 or set(self.attribute_indices.values())!=set(range(1,97)):
            raise ValueError('native identity attribute enum domain')

    @property
    def max_slots(self):return self.config['ICT_IDENTITY_LEARN_COUNT']
    @property
    def min_level(self):return self.config['ICT_IDENTITY_CONDITION_ACTOR_LEVEL']
    def row(self,identity):
        try:return self.identities[identity]
        except KeyError:raise ValueError('identity not in original selectable table') from None
    def talent(self,identity,talent,level):
        try:return self.talents[(identity,talent,level)]
        except KeyError:raise ValueError('talent level not in original table') from None
    def require_identity(self,identity,actor_level,gender):
        row=self.row(identity)
        if row.get('bValid','FALSE')!='TRUE':raise ValueError('identity disabled in original table')
        if actor_level<max(self.min_level,int(row.get('nMinActorLevel',0))):raise ValueError('identity actor level')
        allowed={row.get('enSexDemand','SEX_NONE'),row.get('enSexDemand2','SEX_NONE')}-{'SEX_NONE'}
        # Exact resource names deliberately avoid guessing the caller's numeric
        # model/gender domain. The owner must convert it to original SEX_*.
        if allowed and gender not in allowed:raise ValueError('identity sex demand')
        return row
    def level_for_talents(self,identity,talents):
        level=0
        for stage in (0,1):
            row=self.levels.get((identity,stage))
            if not row:break
            needs=[(int(row.get('iUpgradeTalentID'+str(i),0)),int(row.get('iUpgradeTalentLevel'+str(i),0))) for i in range(1,5)]
            if not any(t for t,n in needs) or not all(not t or talents.get(t,0)>=n for t,n in needs):break
            level=stage+1
        return level
    def talent_cost(self,row,index):
        if index not in self.cost:raise ValueError('original identity index cost missing')
        ratios=self.cost[index]
        # Native 48f6c30/90 divide integer percent by 100 and consumers truncate
        # positive double products. Integer floor is exact for these quantities.
        return {'talent_exp':int(row.get('iConsumeTalentExp',0))*int(ratios['nExpCostPercent'])//100,
                'money':int(row.get('iConsumeMoney',0))*int(ratios['nMoneyCostPercent'])//100,
                'cultivation_exp':int(row.get('iConsumeActorExp',0)),
                'items':[{'template_id':int(row['iConsumeItemID'+str(i)]),'count':int(row.get('iConsumeItemCount'+str(i),0))}
                         for i in range(1,6) if int(row.get('iConsumeItemID'+str(i),0)) and int(row.get('iConsumeItemCount'+str(i),0))]}

    def reset_cost(self,completed_resets):
        """Proven fee/CD preview only; does not invent a refund or remove grants."""
        if type(completed_resets) is not int or completed_resets<0:raise ValueError('identity reset count')
        ordinal=completed_resets+1
        matches=[r for r in self.reset if int(r['nStartTimes'])<=ordinal and
                 (int(r['nEndTimes'])==-1 or ordinal<=int(r['nEndTimes']))]
        if len(matches)!=1:raise ValueError('original identity reset cost range')
        row=matches[0]
        ids=[int(x) for x in row.get('nCostItemId','').split(',') if x]
        counts=[int(x) for x in row.get('nCostItemCount','').split(',') if x]
        if len(ids)!=len(counts):raise ValueError('identity reset item count mismatch')
        return {'ordinal':ordinal,'money_type':row.get('enCostMoneyType'),
                'money':int(row.get('nCostMoneyCount',0)),
                'items':[{'template_id':i,'count':n} for i,n in zip(ids,counts)],
                'cooldown_seconds':int(row.get('nColdDownTime',0))}

    def one_click_preview(self,record,page):
        """Native2fab4e0 UI cost formula, not an authoritative spend plan.

        Its loop skips auto-learn/invalid rows, but does not test linked free
        learning or non-exp costs. Exposing the evidence avoids treating this
        preview alone as proof of the complete server transaction.
        """
        if type(page) is not int or page not in (0,1,2):raise ValueError('identity stage page')
        iid=record['identity_id'];have={r['talent_id']:r['talent_level'] for r in record['talents']}
        nodes=sorted({tid for (identity,tid,lv),row in self.talents.items()
                      if identity==iid and LEVEL_ENUM[row['enIdentityLevel']]==page})
        candidates=[];display_cost=0
        for tid in nodes:
            maximum=max(lv for (identity,node,lv) in self.talents if identity==iid and node==tid)
            for lv in range(have.get(tid,0)+1,maximum+1):
                row=self.talents.get((iid,tid,lv))
                if not row or row.get('m_bIsValid','0') not in ('1','TRUE') or row.get('m_bAutoLearn') in ('1','TRUE'):continue
                candidates.append({'identity_id':iid,'talent_id':tid,'talent_level':lv})
                display_cost+=self.talent_cost(row,record['identity_index'])['talent_exp']
        return {'candidates':candidates,'display_talent_exp_cost':display_cost}
    def effects(self,row):
        out=[]
        for i in range(1,6):
            typ=row.get('iEffect'+str(i)+'Type','ITE_NO_EFFECT')
            if typ!='ITE_NO_EFFECT':out.append({'type':typ,'param1':int(row.get('iEffect'+str(i)+'Param1',0)),
                'param2':int(row.get('iEffect'+str(i)+'Param2',0)),
                'bind':row.get('bItem'+str(i)+'Bind','FALSE')=='TRUE'})
        for prefix in ('enAttrEffect','enDynEffect','enDynTrigger','enDynCond'):
            for i in range(1,3):
                if prefix+str(i) in row:out.append({'type':row[prefix+str(i)],'original':dict(row)})
        return out

    def attributes(self,records):
        """Highest learned level per node, original ADD/MAX and native limits.

        compiler_1252282.xml defines IACT_ADD first/default and IACT_TAKE_MAX.
        This is a server-side reconstruction from original configuration; the
        client receives these 97 integers and does not aggregate them itself.
        """
        live=os.environ.get('TD_FAST_MOVEMENT')=='1'
        out=[0]*97
        for record in records:
            if record['identity_state']!=2:continue
            for node in record['talents']:
                row=self.talent(record['identity_id'],node['talent_id'],node['talent_level'])
                for i in (1,2):
                    name=row.get('enAttrEffect'+str(i))
                    if name in (None,'ITAE_NONE'):continue
                    if name not in self.attribute_rules:raise ValueError('unknown identity attribute effect')
                    rule=self.attribute_rules[name];idx=self.attribute_indices[name]
                    raw_val=row.get('iAttrEffect'+str(i)+'Param1',0)
                    fractional=any('.' in rule[k] for k in ('iLowerBound','iUpperBound'))
                    if live and (fractional or (isinstance(raw_val,str) and '.' in raw_val)):
                        value=int(round(float(raw_val)*100))
                    else:
                        value=int(raw_val)
                    mode=rule.get('enCalType','IACT_ADD')
                    if mode=='IACT_ADD':out[idx]+=value
                    elif mode=='IACT_TAKE_MAX':out[idx]=max(out[idx],value)
                    else:raise ValueError('unknown original identity attribute calculation')
        for name,rule in self.attribute_rules.items():
            idx=self.attribute_indices[name]
            if any('.' in rule[k] for k in ('iLowerBound','iUpperBound')):
                if live:
                    lo=int(round(float(rule['iLowerBound'])*100));hi=int(round(float(rule['iUpperBound'])*100))
                    out[idx]=max(lo,min(hi,out[idx]))
                    continue
                # Original ITAE94 has fractional limit0.6 but C63 is printed
                # as %d and decoded to integer. Its scaling is not established.
                if out[idx]:raise ValueError('identity attribute fractional scaling not audited: '+name)
                continue
            out[idx]=max(int(rule['iLowerBound']),min(int(rule['iUpperBound']),out[idx]))
        return out
