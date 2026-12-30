from pathlib import Path
import json,hashlib
P=Path(__file__).resolve().parent
source=P.parents[1]/'cultivation/runtime_20261031_093007/events.jsonl'
events=[json.loads(line) for line in source.read_text(encoding='utf-8-sig').splitlines()]
payloads=[e.get('payload',e) for e in events]
native=next(e for e in payloads if e.get('kind')=='jingmai_ui_display_vector')
lua=next(e for e in payloads if e.get('kind')=='jingmai_original_display_config')
def unpack(entry):
    if entry['value']['tag']==5:return {str(c['key']):unpack(c) for c in entry['children']}
    return entry['value'].get('value')
config={e['key']:unpack(e) for e in lua['entries']}
groups=list(config['AcupointGroupCfg'].values());shows=list(config['AcuGroupCfg_Show'].values())
assert len(groups)==len(shows)==len(native['names'])==native['max_group']==2
assert [(g['channelId'],g['groupName']) for g in groups]==[(3,'太阴'),(10,'溟泉')]
assert [(s['groupId'],s['need_level'],s['need_eventId']) for s in shows]==[(1,20,0),(2,24,0)]
inventory=json.loads((P/'inventory.json').read_text(encoding='utf-8'))
frame=next(f for f in inventory['chunks'] if f['frame']==2889)
abc=json.loads((P/'frame_02889_124d87e8.abc.json').read_text(encoding='utf-8'))[0]
body=next(b for b in abc['abc']['bodies'] if b['method']==671)
document=dict(source=str(source),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
              original_lua_config=config,native_cache=native,
              gfx=dict(frame=frame,method=671,trait='AcupointPanel.NewAcu_UpdateZoomData',
                       method_offset_in_frame=abc['abc_offset']+body['offset'],length=body['length']),
              native_bridge=dict(registration='0x64075D0',wrapper='0x1F3D480',consumer='0x2FAF940',
                                 display_pair_vector='QSAcupointData+0x1E420',max_group='QSAcupointData+0x1E500'),
              conclusion='The original current build configures exactly Taiyin/channel3 and Mingquan/channel10. Legacy topology rows are not proof of additional visible meridians.')
(P/'display_evidence.json').write_text(json.dumps(document,ensure_ascii=False,indent=2),encoding='utf-8')
print(dict(groups=groups,gates=shows,frame_sha256=frame['sha256'],method_offset=document['gfx']['method_offset_in_frame']))
