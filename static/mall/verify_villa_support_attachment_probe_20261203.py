"""核对真实支持面、子家具换父根和父件平移后的原客户端实体读回。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

HERE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from verify_villa_support_surface_probe_20261203 import main as verify_surfaces


def main(token):
    verify_surfaces(token)
    root=HERE/'offline_sessions';path=root/(token+'.support_surface.json')
    report=json.loads(path.read_bytes())
    if not report['support_attachment']:raise ValueError('not an attachment-sequence session')
    lifecycle=json.loads((root/(token+'.villa_verification.json')).read_bytes())
    expected=[r for r in lifecycle['observations'] if r['kind']=='villa_verify_support_attachment']
    if [r['step'] for r in expected]!=[2,3,4,5]:raise ValueError('attachment server sequence incomplete')
    child=expected[0]['child'];supports=expected[0]['supports']
    if (len(set(supports))!=2 or any(r['child']!=child or r['supports']!=supports for r in expected)
            or [r['parent'] for r in expected]!=[supports[0],supports[1],supports[1],supports[1]]):
        raise ValueError('attachment parent identities differ from the two registered supports')
    versions=[r['version'] for r in expected]
    if versions!=list(range(versions[0],versions[0]+4)):
        raise ValueError('attachment transaction versions are not consecutive')
    delta=[b-a for a,b in zip(expected[1]['position'],expected[2]['position'])]
    if delta!=[200,100,0]:raise ValueError('parent translation did not move the saved child')
    actual=report['attachments']
    if len(actual)!=4 or [r['mid'] for r in actual]!=[0x7211,0x7213,0x7213,0x7212]:
        raise ValueError('original client attachment consumers were not all observed')
    for wanted,seen in zip(expected,actual):
        if seen['child']!=child or seen['found']!=wanted['child_present']:
            raise ValueError('original client child identity or deletion differs')
        if seen['found'] and (seen['template']!=3021 or seen['parent']!=wanted['parent']
                or max(abs(a-b) for a,b in zip(seen['position'],wanted['position']))>.01):
            raise ValueError('original client child parent or world position differs')
    if report['inventory']['child_stock']!=3:raise ValueError('child inventory was not restored')
    hook=root/(token+'.hook.jsonl')
    if sha256(hook.read_bytes()).hexdigest()!=report['hook_sha256']:raise ValueError('attachment hook changed after report')
    handler=None;counts=[]
    for line in hook.read_text(encoding='utf-8').splitlines():
        row=json.loads(line);payload=row.get('payload',{})
        if row.get('type')=='error':raise ValueError('Frida error in attachment session')
        if payload.get('kind')=='villa_native_observed' and payload.get('event')=='handler_returned':handler=payload
        if payload.get('kind')=='villa_support_attachment_observed':
            if handler is None or handler['mid']!=payload['mid']:raise ValueError('attachment lacks its original handler return')
            counts.append(handler['count'])
    if counts!=[1,1,1,1]:raise ValueError('attachment handler row counts differ')
    from housing_placement_protocol import MOVE_ROW
    server=root/(token+'.server.jsonl');move_packets=[]
    for line in server.read_text(encoding='utf-8').splitlines():
        row=json.loads(line)
        if row.get('mid')!=0x7213 or row['kind']!='scheduled_response':continue
        raw=bytes.fromhex(row['hex'])
        if len(raw)!=12+4+MOVE_ROW.size+4 or struct.unpack_from('>i',raw,12)[0]!=1 or raw[-4:]!=bytes(4):
            raise ValueError('expected a single-entity original move update without merged rows')
        move_packets.append(dict(entity=str(MOVE_ROW.unpack_from(raw,16)[0]),rows=1,
            packet_hex=row['hex'],time=row['time']))
    if [r['entity'] for r in move_packets]!=[supports[0],child,supports[1]]:
        raise ValueError('parent translation packet did not contain only support B')
    audit=dict(schema='villa-support-attachment-audit-v1',passed=True,goal_status='active',session=token,
        source_report_sha256=sha256(path.read_bytes()).hexdigest(),child=child,supports=supports,
        server_sequence=expected,original_client_entities=actual,parent_translation_delta=delta,
        original_handler_row_counts=counts,parent_move_row_count=counts[2],
        actual_move_packets=move_packets,parent_only_move_client_propagation_verified=True,
        server_log_sha256=sha256(server.read_bytes()).hexdigest(),
        supports_and_child_recycled=True,boundaries=report['boundaries'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    output=root/(token+'.support_attachment.audit.json')
    output.write_text(json.dumps(audit,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
    if json.loads(output.read_bytes())!=audit:raise ValueError('attachment audit readback differs')
    print(json.dumps(dict(path=str(output),passed=True,child=child,supports=supports,
        parent_translation_delta=delta),ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True)
    main(parser.parse_args().session)
