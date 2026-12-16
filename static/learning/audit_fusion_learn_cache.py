"""Original full187 removes omitted learned groups; no live inspection."""
from pathlib import Path
import contextlib,hashlib,json,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path.insert(0,str(CORE/'static'))
import current_listen_static as n
SPANS=[(0x1d1c7b1,0x15,'World6E0 SkillDataManager owner'),
    (0x1d1c8b6,0x4a,'Old group level reset then learned-hash clear'),
    (0x6f33e0,0x9b,'Original learned hash bucket/node clear'),
    (0x1d1ca40,0x1a,'Only incoming positive-rank entries inserted'),
    (0x2cba732,0x46,'Insertion updates native cache level and dirty state'),
    (0x1ab5e20,0x8c,'Learned-group membership reads manager98/A0 hash'),
    (0x1904c44,0x45,'Unlearned typed-skill shortcut entry invalidation'),
    (0x363b79f,0x28,'Fusion response only marks profile/UI dirty at end')]
def build():
    doc=dict(schema='original-fusion-full187-cache-replacement-proof-v1',read_only=True,
        saved_text_sha256=hashlib.sha256(n.DUMP).hexdigest(),
        facts=['187 handler world+6E0 is the same learned manager used by learned membership1AB5E20.',
            '187 first zeros old resource-cache levels, then invokes6F33E0 on manager+90 to clear the learned hash.',
            '6F33E0 visits every bucket, releases nodes via the original allocator, writes bucket0 and hash size0.',
            '187 inserts only the new positive-rank rows through2CBA5A0; omitted roots do not remain learned.',
            '1904C55 tests learned membership and clears invalid type3 shortcut references.',
            '1B3C updates Wenxin selected cache/UI but is not used as an unlearn guarantee; full187 is required.'],
        integration='After committed fusion profile change send current full187 containing selected fusion and omitting the exact two source roots, then projected343 and current Wenxin snapshot/response.',
        limits=['Static+synthetic CPU cache clear, not a live Flash rendering claim.',
            'CPU allocator release is stubbed; original bucket and size writes are interpreted unchanged.'],
        guards=[dict(va=hex(a),size=size,label=label,bytes=n.rd(a,size).hex(),sha256=hashlib.sha256(n.rd(a,size)).hexdigest())for a,size,label in SPANS])
    (HERE/'fusion_learn_cache_native.json').write_text(json.dumps(doc,indent=2),encoding='utf8')
    with(HERE/'fusion_learn_cache_native.txt').open('w',encoding='utf8')as out,contextlib.redirect_stdout(out):
        for a,size,label in SPANS:print(label);n.dis(a,size)
    return doc
if __name__=='__main__':build();print('Saved full187 learned cache replacement evidence; no live operations')
