"""Strict saved-RPM25 to original full XML join; no live access."""
from pathlib import Path
import hashlib,json,re,sys,xml.etree.ElementTree as E
CORE=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(CORE))
from identity_contract_npc_reader import NPC_IDS,PUBLISHER_IDS,LOW_TREASURE_IDS

def main():
    path=HERE/'activity_resources_20261101_140026.json';blob=path.read_bytes();capture=json.loads(blob);native=capture['snapshot']['identity_npcs']
    if capture.get('read_only')is not True or capture.get('method')!='ReadProcessMemory'or native['missing']or native['requested']!=list(NPC_IDS):
        raise ValueError('reviewed current original25NPC capture')
    index=json.loads((CORE/'static/npc/npc_xml_definitions.json').read_text('utf8'))['rows'];byid={int(r['attributes']['dwNpcID']):r for r in index}
    rows=[];source=CORE.parent/'server_build/out/tablebin_decomp.bin'
    with source.open('rb')as f:
        for n in native['rows']:
            tid=n['id'];offset=byid[tid]['source_offset'];f.seek(offset)
            m=re.match(rb'<mNpcProperty\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*>',f.read(65536))
            if not m:raise ValueError('bounded original NPC openingrecord')
            raw=m[0];a=dict(E.fromstring(raw if raw.endswith(b'/>')else raw[:-1]+b'/>').attrib)
            checks={'symbol':a['dwNpcIDName'],'name':a['szName'],'level':int(a['nLevel']),
                'attribute_template_id':int(a.get('nTmplID','0')),'avatar_id':int(a['iAvatarID'])}
            differences={k:dict(xml=v,native=n[k])for k,v in checks.items()if n[k]!=v}
            rows.append(dict(id=tid,group='publisher'if tid in PUBLISHER_IDS else'lower_treasure'if tid in LOW_TREASURE_IDS else'assassination_broker',
                native=n,original=dict(source_offset=offset,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),raw=raw.hex(),attributes=a),differences=differences))
    doc=dict(schema='original-reviewed-identity-native25-xml-join-v1',source=dict(file=path.name,sha256=hashlib.sha256(blob).hexdigest(),
        exe_sha256=capture['exe_sha256'],npc_stride=native['stride'],source_table=native['source_table']),rows=rows)
    (HERE/'identity_npc_verified_catalog.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    print('source',doc['source']);print('rows',[(r['id'],r['differences'],r['original']['attributes']['enumNpcType'],r['original']['attributes'].get('nMAX_HP'),r['original']['attributes'].get('bFighting'))for r in rows])
if __name__=='__main__':main()
