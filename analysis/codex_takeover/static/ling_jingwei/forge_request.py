from pathlib import Path
p=Path('analysis/codex_takeover/lingshi_protocol.py')
s=p.read_text(encoding='utf8').replace("    if mid==0x207e:",'''    if mid==0x206c:
        if len(body)!=7:raise ValueError('Lingshi forge request length')
        binding,quality,slot,count=struct.unpack('>BBBi',body)
        if binding not in (0,1) or quality not in (1,2,3) or slot>=12 or not 1<=count<=30:raise ValueError('Lingshi forge request bounds')
        return dict(mid=mid,binding=binding,quality=quality,slot=slot,count=count)
    if mid==0x207e:''');p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/native_lingshi_catalog.py');s=p.read_text(encoding='utf8');s+='''

def forge_id_for_enums(quality,slot):
    #2922800 compares nativeForge row[0] and row[4] with the two UI choice
    # integers; the XML row's iId is a lookup identity, not a request field.
    if type(quality) is not int or type(slot) is not int:raise ValueError('invalid forge enum type')
    rows=[r for r in tables()['LingshiForgeTable'] if enum_quality(r['eQualityType'])==quality and enum_slot(r['eSlotType'])==slot]
    if len(rows)!=1:raise ValueError('invalid original forge enum pair')
    return int(rows[0]['iId'])
''';p.write_text(s,encoding='utf8')
