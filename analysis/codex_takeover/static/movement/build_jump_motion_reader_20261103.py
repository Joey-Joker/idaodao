"""Derive independent fixed3 siblings; never edits the fixed8 reader files."""
from pathlib import Path
import hashlib
import json
import sys

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError('Audited source changed: ' + before[:70])
    return text.replace(before, after, 1)


def build_reader():
    source = HERE / 'roll_motion_reader_20261103.py'
    text = source.read_text(encoding='utf-8')
    for before, after in [
        ('Fixed8 behavior-only supplied-reader capture;', 'Fixed3 jump behavior-only supplied-reader capture;'),
        ('No fake FullSkill->fastbehavior relation is constructed.',
         'FullSkill relations are verified separately from canonical fixed3 raw rows; no relation is fabricated.'),
        ('BEHAVIORS=(11060,11061,11062,11063,171191,171192,171193,171194)',
         'BEHAVIORS=(11023,11024,11025)'),
        ('def read_roll_motion(', 'def read_jump_motion('),
        ("schema='original-fixed-roll-motion-resources-v1'", "schema='original-fixed-jump-motion-resources-v1'"),
    ]:
        text = replace_once(text, before, after)
    text = replace_once(text, '\n\ndef read_jump_motion(',
                        '\nDERIVED_ROLL_READER_SHA=' + repr(digest(source)) + '\n\ndef read_jump_motion(')
    output = HERE / 'jump_motion_reader_20261103.py'
    output.write_text(text, encoding='utf-8')


LOAD_MANIFEST = '''def load_manifest():
    raw=REQUEST.read_bytes()
    if len(raw)>65536:raise ValueError('Fixed jump manifest size bound')
    doc=json.loads(raw)
    if(doc.get('schema')!='fixed-three-jump-behavior-resource-request-v1'or doc.get('read_only')is not True
        or doc.get('behavior_ids')!=list(BEHAVIORS)or doc.get('limits')!=dict(rpm_bytes=1048576,reader_bytes=983040,seconds=10,node_chain=128)
        or doc.get('requested_views')!=dict(usages=[32,1],strike_types=[0,1],filter=False)):
        raise ValueError('Exact fixed3 jump request scope required')
    sources=doc.get('sources')
    if type(sources)is not list or not 8<=len(sources)<=32:raise ValueError('Bounded exact jump source manifest required')
    seen=set()
    for item in sources:
        relative=item.get('path');path=(HERE/relative).resolve()if type(relative)is str else None
        if path is None or not path.is_relative_to(HERE.resolve())or relative in seen:raise ValueError('Local unique manifest source required')
        seen.add(relative)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=item.get('sha256'):raise ValueError('Bound jump manifest source changed:'+relative)
    if hashlib.sha256((HERE/'static/combat/basic_attack_motion_reader.py').read_bytes()).hexdigest()!=AUDITED_READER_SHA:
        raise ValueError('Audited typed reader source changed')
    if hashlib.sha256((HERE/'static/movement/roll_motion_reader_20261103.py').read_bytes()).hexdigest()!=DERIVED_ROLL_READER_SHA:
        raise ValueError('Audited fixed8 parent reader source changed')
    if original_rows()!=doc.get('original_rows'):raise ValueError('Original fixed3 full-row relation changed')
    return doc


def original_rows():
    import struct
    from native_first_jump import source
    material=source();rows=material['rows'];expected={1101091:11023,1101291:11024,1101391:11025}
    if set(rows)!=set(expected):raise ValueError('Exact original fixed3 source IDs required')
    out=[]
    for sid,bid in expected.items():
        row=rows[sid];raw=bytes.fromhex(row['raw_hex'])
        if(len(raw)!=0x238 or struct.unpack_from('<I',raw,0x1A0)[0]!=bid or row['behaviorID']!=bid
            or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']):raise ValueError('Full original jump behavior relation required')
        ops=[op for f in row['functions']['LogicFunc']['frames']for op in f['operations']]
        literals={}
        for name in('Soar','Slide'):
            matches=[o for o in ops if o['operation_name']==name]
            if len(matches)!=1:raise ValueError('Exact original jump motion source required')
            literals[name]=[a['value']for a in matches[0]['arguments']]
        out.append(dict(skill_id=sid,behavior_id=bid,raw_size=len(raw),raw_sha256=row['raw_sha256'],
            canonical_sha256=material['sha256'],capture_sha256=material['capture_sha256'],**literals))
    return out


'''


def build_wrapper():
    source = CORE / 'read_roll_motion_resources.py'
    text = source.read_text(encoding='utf-8')
    start = text.index('def load_manifest():')
    end = text.index('def source_hashes(', start)
    text = text[:start] + LOAD_MANIFEST + text[end:]
    # New namespace only; original fixed8 files are never changed.
    text = text.replace('roll_motion', 'jump_motion').replace('fixed8', 'fixed3')
    text = text.replace('fixed-eight-roll', 'fixed-three-jump').replace('cached-roll', 'cached-jump')
    text = text.replace(' roll ', ' jump ')
    text = text.replace('Audited fixed3 parent reader source changed', 'Audited fixed8 parent reader source changed')
    # The parent provenance path refers to the preserved original reader.
    text = text.replace("'static/movement/jump_motion_reader_20261103.py').read_bytes()).hexdigest()!=DERIVED_ROLL_READER_SHA",
                        "'static/movement/roll_motion_reader_20261103.py').read_bytes()).hexdigest()!=DERIVED_ROLL_READER_SHA")
    text = text.replace('BEHAVIORS,AUDITED_READER_SHA', 'BEHAVIORS,AUDITED_READER_SHA,DERIVED_ROLL_READER_SHA')
    (CORE / 'read_jump_motion_resources.py').write_text(text, encoding='utf-8')


def build_manifest():
    import read_jump_motion_resources as wrapper
    paths = [
        'native_first_jump.py', 'static/movement/native_jump_full_rows.json',
        'static/movement/97ee5dbdee424130bfc03c0e3d2b8a7d_buff_jumps.json',
        'read_roll_motion_resources.py', 'static/movement/roll_motion_reader_20261103.py',
        'static/movement/build_roll_motion_reader_20261103.py',
        'static/combat/basic_attack_motion_reader.py',
        'static/combat/gaibang_skill_lookup_native.json',
        'static/combat/gaibang_behavior_lookup_native.json',
        'static/combat/gaibang_skill_lookup_native.txt',
        'static/combat/gaibang_behavior_lookup_native.txt',
        'static/movement/build_jump_motion_reader_20261103.py',
    ]
    doc = dict(schema='fixed-three-jump-behavior-resource-request-v1', read_only=True,
               behavior_ids=[11023, 11024, 11025], original_rows=wrapper.original_rows(),
               requested_views=dict(usages=[32,1], strike_types=[0,1], filter=False),
               sources=[dict(path=p, sha256=digest(CORE/p)) for p in sorted(paths)],
               limits=dict(rpm_bytes=1048576,reader_bytes=983040,seconds=10,node_chain=128),
               policy='Only fixed3 cached behavior definitions; no getter/materialization; all original usages, strikes, typed events, raw flags and unknown RTTI headers retained. Empty cached groups are unknown. No physics duration inferred from SoarD.')
    (HERE/'jump_motion_request_20261103.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    wrapper.load_manifest()


if __name__ == '__main__':
    build_reader()
    build_wrapper()
    build_manifest()
    print('Independent fixed3 jump reader and manifest prepared. No RPM performed.')
