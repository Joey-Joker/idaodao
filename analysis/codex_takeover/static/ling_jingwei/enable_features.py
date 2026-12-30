from pathlib import Path
p=Path('analysis/codex_takeover/lingshi_protocol.py');s=p.read_text(encoding='utf8');s+='''

def feature_response(slot,level,ret=0):
    return response(0x207b,struct.pack('>iBi',_int(ret,-2**31,2**31-1),_int(slot,0,11),_int(level,0,10)))
''';p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/native_lingshi.py');s=p.read_text(encoding='utf8').replace('REQUESTS=(0x206c,0x207e)','REQUESTS=(0x206c,0x207a,0x207e)')
s=s.replace("    if mid==0x207e:return", "    if mid==0x207a:return {'mid':mid,'action':'slot_upgrade','slot':row['slot']}\n    if mid==0x207e:return")
s=s.replace("    context=dict(role)","    if request.get('action')=='slot_upgrade':\n        from lingshi_features import quote_upgrade\n        return quote_upgrade(role,progress,request,wall_now)\n    context=dict(role)")
s=s.replace("    if request.get('action')=='forge':return", "    if request.get('action')=='slot_upgrade':return protocol.feature_response(request['slot'],0,ret=-120008)\n    if request.get('action')=='forge':return")
p.write_text(s,encoding='utf8')
