"""Build a bounded 320 -> 32b,3fd replay; never install or run it.

Wire schema transcribed from native 3b05fd0/3934360/3932eb0/3934100.
This is a scene-loader discovery experiment, not a complete game server.
"""
from pathlib import Path
import argparse
import hashlib
import json
import struct
import time
import re
import decimal
import xml.etree.ElementTree as ET
from build_create_role_probe import Reader, cs, records_from_file, grouping

HERE = Path(__file__).resolve().parent


def decode_scene(data):
    r = Reader(data)
    assert r.number('I') == len(data)
    assert r.number('I') == r.number('I') == 0x3fd
    uid, ret = r.number('I'), r.number('i')
    base_start = r.pos
    base_uid, actor, name = r.number('I'), r.number('Q'), r.string()
    model, model_count = r.model()
    career = r.number('i')
    primary = [r.number('i') for _ in range(6)]
    power = [r.number('i') for _ in range(15)]
    level, exp, map_id = r.number('i'), r.number('Q'), r.number('i')
    weather = [r.number('i') for _ in range(3)]
    assert 0 <= weather[2] <= 2
    forecasts = [r.number('i') for _ in range(weather[2])]
    x, y, layer, direction = r.number('i'), r.number('i'), r.number('i'), r.number('f')
    lastlogin, lastlogout, instance, scene = r.number('i'), r.number('i'), r.number('Q'), r.number('i')
    block, fake_name = r.number('B'), r.string()
    exp_pool = [r.number('Q') for _ in range(6)]
    xiuwei = r.number('Q')
    xiuwei_pool = [r.number('Q') for _ in range(6)]
    created = r.number('i')
    used_changed, used_count = r.number('i'), r.number('i')
    assert 0 <= used_count <= 2
    used_names = [r.string().decode() for _ in range(used_count)]
    initial_name, prereg = r.string(), r.number('i')
    z, lastip, poetry, display = r.number('i'), r.number('i'), r.number('Q'), r.number('B')
    base_bytes = r.pos - base_start
    fight = [r.number('i') for _ in range(169)]
    extra = [r.number('i') for _ in range(2)]
    r.end()  # Scene group has NO login-group UID/connect-id suffix.
    assert uid == base_uid and ret == 0
    return dict(uid=uid, actor=actor, name=name.decode(), career=career, level=level,
                model_bytes=len(model), model_count=model_count, base_bytes=base_bytes,
                map_id=map_id, x=x, y=y, z=z, layer=layer, direction=direction,
                power_points=power, nonzero_fight={i:v for i,v in enumerate(fight) if v},
                weather=weather, initial_name=initial_name.decode(), previous_names=used_names,last_name_change=used_changed,
                extra=extra,instance=instance,scene=scene)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--enter-candidate', type=Path, default=HERE/'enter_game_candidate.dat')
    ap.add_argument('--z', type=int, required=True, help='Explicit experimental Z; ordinary birth config has no Z')
    args = ap.parse_args()
    records = records_from_file(args.enter_candidate)
    assert [(m,d) for m,d,_ in records] == [(0x2e4,1),(0x2ef,0),(0x2f8,1),(0x303,0),(0x320,1),(0x32b,0),(0x320,1)]
    rq = Reader(records[2][2][24:])
    assert rq.number('I') == 0x2f8
    uid, name = rq.number('I'), rq.string()
    model, model_count = rq.model()
    equipment, career = rq.number('i'), rq.number('i')
    rq.take(8)
    rq.end()
    ci = Reader(records[3][2][12:])
    assert ci.number('i') == 0
    actor, expire, create_name, newbie = ci.number('Q'), ci.number('i'), ci.string(), ci.number('i')
    create_model, _ = ci.model()
    cc, level, map_id, x, y = [ci.number('i') for _ in range(5)]
    assert create_name == name and create_model == model and cc == career == 2
    assert (level,map_id,x,y) == (1,10001,269200,362800)
    assert struct.unpack_from('>IQ',records[5][2],12) == (uid,actor)
    attr_path = HERE/'static/attr_career2_level1.json'
    attrs = json.loads(attr_path.read_text(encoding='utf-8-sig'))
    enum_path = HERE/'static/attr_res_enum_values.json'
    assert attrs['career']=='AC_BADAO' and attrs['level']=='1'
    # Resource enum values do NOT equal wire Fight indexes: MAGIC_ATK/DEF
    # were inserted at E_RES37/38 but occupy definition IDs130/131.
    # Definition Id-1 agrees with all checked native HP/MP/NUQI/DINGLI/XP
    # and custom-resource consumers. Unchecked fields remain probe assumptions.
    # Fractional precision needs a separately verified scaling consumer.
    enums = [e for e in json.loads(enum_path.read_text(encoding='utf-8-sig'))
             if e['enum'].startswith('E_RES_ATTR_') and 'FORMAT' not in e['enum']]
    assert sorted(e['value'] for e in enums)==list(range(169))
    definition_path = HERE/'static/attr_definition_original.xml'
    xml = re.sub(r'\s+\[XlsProp\]="[^"]*"','',definition_path.read_text(encoding='utf-8-sig'))
    definitions = {e.get('m_eAttrName'):e.attrib for e in ET.fromstring(xml).iter()
                   if e.get('m_eAttrName')}
    selected, attr_mapping, skipped = {}, [], []
    for e in enums:
        key = e['enum'].removeprefix('E_RES_').lower()
        if key not in attrs:
            continue
        d = definitions.get(e['enum'],{})
        value = decimal.Decimal(attrs[key])
        if d.get('m_fPrecision')!='1' or value!=value.to_integral_value():
            skipped.append(dict(enum=e['enum'],resource_key=key,value=attrs[key],
                                precision=d.get('m_fPrecision'),reason='wire scaling not verified'))
            continue
        wire_index = int(d['Id'])-1
        assert 0 <= wire_index < 169 and wire_index not in selected
        selected[wire_index] = key
        attr_mapping.append(dict(enum=e['enum'],index=wire_index,resource_enum_value=e['value'],
                                 definition_id=int(d['Id']),resource_key=key,
                                 resource_value=attrs[key],wire_value=int(value),precision='1',
                                 enum_registration=e['va']))
    fight = [0]*169
    for index,key in selected.items():
        fight[index] = int(attrs[key])
    assert selected[0]=='attr_max_hp' and selected[1]=='attr_max_mp'
    assert selected[57]=='attr_speed_walk' and selected[58]=='attr_speed_soar'
    assert selected[62]=='attr_dingli_max' and selected[64]=='attr_xp_max'
    assert selected[74]=='attr_custom_0_max'
    power = [0]*15
    power[0], power[1] = fight[0], fight[1]
    fields, chunks, pos = [], [], 20
    def put(label, fmt=None, values=(), raw=None):
        nonlocal pos
        b = raw if raw is not None else struct.pack('>'+fmt,*values)
        fields.append(dict(field=label,inner_offset=pos,wire_bytes=len(b)))
        chunks.append(b)
        pos += len(b)
    now = int(time.time())
    put('dwUser_id/ullActor_id','IQ',(uid,actor))
    put('szActor_name',raw=cs(name))
    put('stActor_full_model',raw=model)
    put('iCareer','i',(career,))
    put('primary_attributes[6]','6i',(0,)*6)
    put('power_points[15]','15i',power)
    put('iLevel/ullExp/iMap','iQi',(level,0,map_id))
    put('stWeather current/transition/forecast_count','3i',(0,0,0))
    put('iPos_x/iPos_y/iLayer/fDirection','iiif',(x,y,0,0.0))
    put('lastlogin/lastlogout/instance/scene/block','iiQiB',(now,0,0,0,0))
    put('szActor_fake_name',raw=cs(b''))
    put('exp_pool[6]/ullXiuwei/xiuwei_pool[6]','13Q',(0,)*13)
    put('iCreate_time','i',(now,))
    put('stUsed_name',raw=struct.pack('>ii',0,0)+cs(name)+struct.pack('>i',0))
    put('iPos_z/iLast_login_ip/ullPoetry_serial/chDisplay_mode','iiQB',(args.z,0,0,0))
    base_bytes = sum(map(len,chunks))
    put('stFight[169]','169i',fight)
    put('stExtra total_game_time/curr_game_ts','ii',(0,now))
    response = struct.pack('>IIIii',pos,0x3fd,0x3fd,uid,0)+b''.join(chunks)
    decoded = decode_scene(response)
    assert decoded['base_bytes']==base_bytes and len(response)==pos
    assert decoded['power_points']==power and decoded['nonzero_fight']=={i:v for i,v in enumerate(fight) if v}
    # Keep captured final request as the EOF phantom separator.
    records = records[:-1]+[(0x3fd,0,response),records[-1]]
    grouped = grouping(records+[(0,0,b'')])
    assert [m for m,_,_ in grouped[0x320][0]]==[0x32b,0x3fd]
    assert grouped[0x320][1]==[(0,0,b'')]
    encoded = b''.join(struct.pack('<hiB',m,len(b),d)+b for m,d,b in records)
    out = HERE/'scene_candidate.dat'
    out.write_bytes(encoded)
    assert records_from_file(out)==records
    manifest = dict(scope='One scene-loader discovery experiment; no complete battle/world simulation',
        candidate_sha256=hashlib.sha256(encoded).hexdigest(),candidate_bytes=len(encoded),
        parent_sha256=hashlib.sha256(args.enter_candidate.read_bytes()).hexdigest(),
        response_inner_bytes=len(response),response_wire_bytes=len(response)+4,decoded=decoded,fields=fields,
        decoded_memory_offsets={'stInfo':12,'map_id':0x654,'x':0x66c,'y':0x670,'z':0x789,'fight':0x79a},
        evidence={'union':'3c32070 -> 3b05fd0','stInfo':'3934360','base':'3932eb0','fight':'3934100',
                  'group':'3c3c6f0 no UID/connect-id suffix','handler':'1d0f1b0; stInfo=input+0xc at1d0f379',
                  'attrs':str(attr_path),'enum':str(enum_path),'attr_definitions':str(definition_path),
                  'spawn':'static/map_evidence_RoleRuntimeCfgTable.xml'},
        attr_mapping=attr_mapping,skipped_attrs=skipped,
        assumptions=['3fd placed after accepted32b in same320 reply group; real server timing unavailable',
                     'Z explicitly supplied; ordinary role birth resource does not specify Z',
                     'power_points[0]/[1] initialized to resource max HP/MP; matched consumer layout',
                     'Fight index=definition Id-1 supported by native resource consumers; not E_RES enum ordinal',
                     'Direct name matches with precision1 integer resources set; unmatched/scaled fight attributes and primary/current pools zero',
                     'Weather, instance UID, scene ID, timestamps and remaining state are experimental defaults',
                     'No NPC/quests/skills/inventory/authoritative world simulation implemented'],
        checks=['captured create model UID/career verified','create response identity and true birth values match',
                'full3fd field decoder exact consumption','fixed169 fight entries','no login group tail',
                'all replay records roundtrip','320 first group32b+3fd, phantom isolated behind request boundary'])
    (HERE/'scene_candidate.manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:manifest[k] for k in ('candidate_sha256','candidate_bytes','response_inner_bytes','decoded')},ensure_ascii=False))


if __name__=='__main__':
    main()
