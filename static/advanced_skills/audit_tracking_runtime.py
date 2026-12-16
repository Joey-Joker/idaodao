"""Summarize the bounded222235 pure capture; no client/process/core actions."""
import hashlib
import json
from pathlib import Path
import struct

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
SOURCE=ROOT/'static/cultivation/runtime_20261031_222235/events.jsonl'
snapshot=next(json.loads(s)['payload']['snapshot'] for s in SOURCE.read_text(encoding='utf-8-sig').splitlines()
              if json.loads(s).get('payload',{}).get('kind')=='wudu_tracking_resources')


def compact_function(fn):
    return [{'conditions':[{'op':c['operation_name'],'arguments':[a.get('value') for a in c.get('arguments',[])]}
                            for c in frame['conditions']],
             'operations':[{'op':c['operation_name'],'arguments':[a.get('value') for a in c.get('arguments',[])]}
                            for c in frame['operations']]} for frame in fn.get('frames',[])]


def skill(row):
    raw=struct.pack('<32I',*row['words'])
    return {**row,'cast_type_at54':struct.unpack_from('<I',raw,0x54)[0],
            'cast_length_ms_at5c':struct.unpack_from('<f',raw,0x5c)[0]}


def behavior(row):
    result={'id':row['id'],'definition':row['definition'],'error':row.get('error'),
            'count':len(row['events']),'phases':sorted(set((e['group'],e['usage'],e['strikeType'],e['caseType']) for e in row['events'])),
            'animations':[],'type2_argument_samples':[],'motion':[],'fall':[]}
    for event in row['events']:
        if event['type'] not in (0,2,3,5,6,86):continue
        raw=bytes.fromhex(event['untyped_sample64'])
        item={k:event[k] for k in ('pointer','group','usage','strikeTime','strikeType','caseType','type','leftTime','duration')}
        item['class_name']=event.get('class_name');item['sample64_hex']=event['untyped_sample64']
        if event['type']==2:
            item['native_u32_argument_at14']=struct.unpack_from('<I',raw,0x14)[0]
            item['interpretation_limit']='Not automatically a server Buff application or sourceRID; untyped sample boundary preserved.'
            result['type2_argument_samples'].append(item)
        elif event['type']==0:result['animations'].append(item)
        elif event['type']==86:result['fall'].append(item)
        else:
            if event['type']==6:item['dash_fields']={
                'type':struct.unpack_from('<I',raw,20)[0],'target':struct.unpack_from('<I',raw,24)[0],
                'distance':struct.unpack_from('<f',raw,28)[0],'distance_max':struct.unpack_from('<f',raw,32)[0],
                'rotate_angle':struct.unpack_from('<f',raw,36)[0],'vertical_approach':raw[40],
                'vertical_to_target':struct.unpack_from('<f',raw,44)[0],
                'reference_position_type':struct.unpack_from('<I',raw,48)[0],'ignore_block':raw[52]}
            result['motion'].append(item)
    return result


statement_summaries=[{'id':r['id'],'definition':r.get('definition'),
    'functions':{name:compact_function(fn) for name,fn in r['functions'].items() if fn.get('frames')},
    'errors':{name:fn['error'] for name,fn in r['functions'].items() if fn.get('error')}} for r in snapshot['statements']]
buff_summaries=[{**{k:v for k,v in r.items() if k not in ('functions','raw')},
    'raw':r['raw'],'functions':{name:compact_function(fn) for name,fn in r['functions'].items() if fn.get('frames')},
    'function_errors':{name:fn['error'] for name,fn in r['functions'].items() if fn.get('error')}} for r in snapshot['buffs']]
assert len(snapshot['definitions']['rows'])==20 and len(buff_summaries)==10
assert not snapshot['buff_missing']
calls=[{'skill':r['id'],'member':name,'action':c['op'],'arguments':c['arguments']}
       for r in statement_summaries for name,frames in r['functions'].items() for frame in frames
       for c in frame['operations'] if c['op'] in ('AddBuff','CastSkill')]
assert calls==[{'skill':17104001,'member':'LogicFunc','action':'AddBuff','arguments':a} for a in (
    ['EventSource','EventSource','171041','1000','1','0','1','None'],
    ['EventSource','EventSource','1065','900','1','0','1','None'])]
result={'schema_version':1,'source':str(SOURCE),'sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
 'coverage':{'skills':20,'buffs':10,'buff_missing':snapshot['buff_missing'],'behavior_missing':snapshot['behavior_missing']},
 'definitions':[skill(r) for r in snapshot['definitions']['rows']],
 'statements':statement_summaries,'buffs':buff_summaries,'explicit_AddBuff_CastSkill_actions':calls,
 'behaviors':[behavior(r) for r in snapshot['behaviors'] if r['id'] in (171101,171103,171019,171040,171042,171043,171301)],
 'findings':{
    'parasite_entry_target_existing_buff_gate':171100,
    'poison_row_171405_group':171401,'poison_row_171405_level':5,
    'selected_target_is_eligibility':False,
    'exact_tracking_marker_confirmed':False,'skill_to_target_buff_application_confirmed':False,
    'original_owner_filter_confirmed':False,'original_runtime_lifetime_confirmed':False,
    'client_buff_reflection_complete_va_range':['0x48C2C90','0x48C4CE4'],
    'client_buff_has_named_server_duration_owner_field':False,
    'explicit_cast_to_landing17104301_present':False},
 'next_minimal_evidence':['Read actual stBuff rows withGroup171401; do not assume contiguous ID arithmetic.',
    'Read names/descriptions containing追魂/标记/噬魂 to find a separate hidden marker.',
    'Original server/default skill hit logic is required to prove parasite/poison application and source ownership.',
    'A currently selected target alone must never satisfy the explicit required-marker gate.']}
(HERE/'tracking_runtime_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('20 skills/10 Buffs audited; only2 explicit AddBuff actions (both Feique self), no explicit target-mark apply or landing CastSkill')
