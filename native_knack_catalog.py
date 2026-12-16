"""Pure current-version 诀要 references and selection validation.

No persistence, unlock grants, automatic selection, costs, packets or native
calls. Returned decorator IDs are original bindings, not a claim that their
authoritative combat callbacks have been implemented.
"""
import copy
import json
from pathlib import Path

PATH=Path(__file__).resolve().parent/'static/knack/catalog.json'

class KnackError(ValueError):
    pass

def integer(value,low,high,label):
    if type(value) is not int or not low<=value<=high:
        raise KnackError('Invalid '+label)
    return value

class KnackCatalog:
    def __init__(self,path=PATH):
        doc=json.loads(Path(path).read_text(encoding='utf-8'))
        if doc.get('schema')!='original-knack-resources' or doc.get('version')!=1:
            raise KnackError('Unsupported Knack catalog')
        self.source_sha256=doc['source_sha256']
        self.sources=copy.deepcopy(doc['sources'])
        rows=doc['tables']['KnackCfgTable']
        self._rows={r['iKnackID']:copy.deepcopy(r) for r in rows}
        if len(self._rows)!=len(rows):raise KnackError('Duplicate Knack ID')
        self._slots={};self._parents={}
        for career in range(14):
            points=sorted((r for r in rows if r['bIsKnackPoint'] and r['eCareer']==career),key=lambda r:r['iKnackPointPos'])
            if [r['iKnackPointPos'] for r in points]!=list(range(6)):
                raise KnackError('Incomplete career Knack positions')
            self._slots[career]=[r['iKnackID'] for r in points]
            for point in points:
                children=point['iSelectKnackIDGroupArray']
                if len(children)!=3 or len(set(children))!=3 or point['iDefaultSelectKnackID'] not in children:
                    raise KnackError('Invalid Knack option/default references')
                if point['iSkillDecoID']!=0:raise KnackError('Knack point has an unexpected decorator')
                for knack_id in children:
                    child=self._rows.get(knack_id)
                    if child is None or child['bIsKnackPoint'] or child['eCareer']!=career or child['iUnlockPosActorLevel']!=point['iUnlockPosActorLevel'] or child['iSkillDecoID']<=0:
                        raise KnackError('Invalid Knack child/decorator binding')
                    if knack_id in self._parents:raise KnackError('Ambiguous Knack child parent')
                    self._parents[knack_id]=point['iKnackID']
        if set(self._parents)!={r['iKnackID'] for r in rows if not r['bIsKnackPoint']}:
            raise KnackError('Unreferenced Knack options')
        self._default_plans={}
        for entry in doc.get('default_plans',[]):
            career=integer(entry.get('career'),0,13,'default plan career')
            if career in self._default_plans:raise KnackError('Duplicate default plan career')
            plans=entry.get('plans')
            if type(plans) is not list or len(plans)!=3 or [p['index'] for p in plans]!=[0,1,2]:
                raise KnackError('Incomplete original default plans')
            for plan in plans:
                self.validate_page_ids(career,255,plan['knack_ids'])
                if type(plan['name']) is not str or not plan['name']:raise KnackError('Invalid original default plan name')
            self._default_plans[career]=copy.deepcopy(plans)
        if set(self._default_plans)!=set(range(14)):raise KnackError('Missing original career default plans')

    def row(self,knack_id):
        row=self._rows.get(integer(knack_id,1,2**31-1,'Knack ID'))
        if row is None:raise KnackError('Unknown Knack ID')
        return copy.deepcopy(row)

    def slots(self,career):
        integer(career,0,13,'career')
        return [self.row(i) for i in self._slots[career]]

    def options(self,career,slot):
        integer(career,0,13,'career');integer(slot,0,5,'Knack slot')
        point=self._rows[self._slots[career][slot]]
        return [self.row(i) for i in point['iSelectKnackIDGroupArray']]

    def selection_deco_ids(self,career,level,slot,knack_id):
        """Validate an explicit selection; return only its actual deco IDs.

        Ownership/unlocked state is separate and must be checked by the caller.
        A child's own iKnackPointPos is NOT a slot binding (usually it is zero).
        """
        integer(career,0,13,'career');integer(level,1,255,'role level')
        integer(slot,0,5,'Knack slot');integer(knack_id,1,2**31-1,'Knack ID')
        point=self._rows[self._slots[career][slot]]
        if knack_id not in point['iSelectKnackIDGroupArray']:
            raise KnackError('诀要与当前职业或孔位不匹配')
        row=self._rows[knack_id]
        if level<max(point['iUnlockPosActorLevel'],row['iUnlockPosActorLevel']):
            raise KnackError('角色等级不足以使用此诀要')
        return [row['iSkillDecoID']]

    def normalize_selections(self,career,level,records):
        """Validate sparse [{slot,knack_id}] without filling default choices."""
        integer(career,0,13,'career');integer(level,1,255,'role level')
        if type(records) is not list or len(records)>6:raise KnackError('Invalid Knack selections')
        out=[];seen=set()
        for record in records:
            if type(record) is not dict or set(record)!={'slot','knack_id'}:
                raise KnackError('Invalid Knack selection record')
            slot=integer(record['slot'],0,5,'Knack slot')
            if slot in seen:raise KnackError('Duplicate Knack slot')
            seen.add(slot)
            self.selection_deco_ids(career,level,slot,record['knack_id'])
            out.append(dict(slot=slot,knack_id=record['knack_id']))
        return sorted(out,key=lambda r:r['slot'])

    def page_deco_ids(self,career,level,records):
        """Return the selected page's decorators; empty slots remain empty."""
        result=[]
        for record in self.normalize_selections(career,level,records):
            result.extend(self.selection_deco_ids(career,level,record['slot'],record['knack_id']))
        return result

    def validate_page_ids(self,career,level,ids):
        """Validate native six-position page IDs (zero means unselected)."""
        integer(career,0,13,'career');integer(level,1,255,'role level')
        if type(ids) is not list or len(ids)!=6:raise KnackError('Invalid six-slot Knack page')
        records=[]
        for slot,knack_id in enumerate(ids):
            integer(knack_id,0,2**31-1,'Knack ID')
            if knack_id:
                self.selection_deco_ids(career,level,slot,knack_id)
                records.append(dict(slot=slot,knack_id=knack_id))
        return records

    def resource_default_plan(self,career):
        """Original suggestions, including level-locked slots; not saved state.

        Callers explicitly choosing a default plan must validate level/unlock
        requirements before applying it. This method never grants the plan.
        """
        return [dict(slot=p['iKnackPointPos'],knack_id=p['iDefaultSelectKnackID']) for p in self.slots(career)]

    def default_plans(self,career):
        """Original Lua recommendations, not automatically created pages.

        Original UI marks system recommendations read-only for renaming and
        individual selections. Page creation/unlock/cost policy is external.
        """
        integer(career,0,13,'career')
        return copy.deepcopy(self._default_plans[career])

    def readonly_stats(self,career,level):
        integer(level,1,255,'role level')
        points=self.slots(career)
        return dict(career=career,slot_count=6,option_count=18,
            level_eligible_slot_count=sum(level>=p['iUnlockPosActorLevel'] for p in points),
            slots=[dict(slot=p['iKnackPointPos'],point_id=p['iKnackID'],
                required_level=p['iUnlockPosActorLevel'],level_eligible=level>=p['iUnlockPosActorLevel'],
                option_ids=list(p['iSelectKnackIDGroupArray']),
                resource_default_id=p['iDefaultSelectKnackID']) for p in points],
            unlock_cost=dict(status='not_defined_in_KnackCfgTable',currency=None,amount=None),
            default_plan_count=len(self._default_plans[career]),
            combat_effects='Original skill decorator references; authoritative callbacks require separate support')

def selection_deco_ids(career,level,slot,knack_id):
    """Convenience pure API; applications may retain a KnackCatalog instance."""
    return KnackCatalog().selection_deco_ids(career,level,slot,knack_id)
