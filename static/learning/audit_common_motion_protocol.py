"""Saved native cast-event schema/consumer proof; no runtime operations."""
from pathlib import Path
import contextlib,hashlib,json,struct,sys
CORE=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(CORE/'static'))
import current_listen_static as n

def build():
    blocks=[(0x3BEC650,0x14B),(0x3BEAEB0,0x109),(0x392B460,0x3A),(0x3BE9A40,0x3A),
        (0x2CC4629,0x29),(0x2CC4775,0x80),(0x2CC48B8,0x22),(0x2CC4B17,0x23),
        (0x371781F,0x34),(0x37178B6,0x45)]
    events={}
    for kind in(30,31,45,46,47,54):
        debug=n.IB+struct.unpack('<I',n.rd(0x3BEFB7C+(kind-1)*4,4))[0]
        index=n.rd(0x2CC5180+kind-1,1)[0]
        consumer=n.IB+struct.unpack('<I',n.rd(0x2CC50F0+index*4,4))[0]
        events[str(kind)]=dict(debug_switch=hex(debug),consumer=hex(consumer))
    doc=dict(schema='original-common-motion-event-proof-v1',read_only=True,saved_text_sha256=hashlib.sha256(n.DUMP).hexdigest(),events=events,
        wire={'45':dict(name='stEffectStartSoar',fields=['iHeight:i32','iDistance:i32','iSoarTime:i32','iSlideVelocitye:i32','iSlideVelocityMax:i32','iSlideGravity:i32','fSlideSpeedFactor:f32'],payload_bytes=28),
            '46':dict(name='stEffectStartDescend',fields=['iGravity:i32','fSpeedFactor:f32','iVelocity:i32','iVelocityMax:i32','iStartTime:i32'],payload_bytes=20),
            '47':dict(name='stEffectSmash',fields=['bTargetIdx:u8'],payload_bytes=1),
            '54':dict(name='stEffectStartAscend',fields=['ch_reserved:u8'],payload_bytes=1)},
        facts=['Soar45 iHeight is added directly to current physicalZ and pushed into behavior path+30 at2CC4629..4643.',
            'Slide46 native gravity/velocity/max multiply by-(2-sceneCompressionFlag);speedFactor copied unchanged.',
            'Ascend54 only selects current behavior state3;Smash47 selects state5/increments counter,no coordinates.',
            'Event30 is default/no-payload/no-op in the audited decoder/debug/consumer switches,not a verified vertical path.',
            'Native Soar preprocessorA is heading-scaled XYoffset (Cfalse additionally multiplies moveSpeed/650);B is direct physicalZoffset.',
            'Soar scriptD/time unit and precise original scheduling are not proved here;the codec never derives them.',
            'Event31 and45 both append path nodes;successful joint decoding does not prove safe simultaneous movement.'],
        offline_policy_boundary=['Any new time window must be explicitly labelled offline,not inferred fromGCD or reused as speed/distance.',
            'If translating Slide velocity/gravity into endpoint geometry,use an explicit chosen time and declared physical-unit policy(v*t,0.5*g*t^2),not speed as distance.',
            'Use original terrain/collision samples and compression for event31 Z;do not copy physicalZ blindly into wire24bitZ.',
            'This work validates serialization/static semantics,not actual native trajectory arrival or original server timing.'],
        blocks=[dict(va=hex(a),size=size,raw=n.rd(a,size).hex(),sha256=hashlib.sha256(n.rd(a,size)).hexdigest())for a,size in blocks])
    if struct.unpack('<f',n.rd(0x582FD54,4))[0]!=650:raise ValueError('Original Soar scaling constant changed')
    (HERE/'common_motion_protocol_evidence.json').write_text(json.dumps(doc,indent=2),encoding='utf8')
    with(HERE/'common_motion_protocol_evidence.txt').open('w',encoding='utf8')as out,contextlib.redirect_stdout(out):
        for a,size in blocks:n.dis(a,size)
    return doc

if __name__=='__main__':print(build()['events'])
