"""保存原生技能击杀事件的解码及动作消费证据；只读历史客户端副本。"""
from pathlib import Path
import contextlib,hashlib,json,struct,sys
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static')]
import current_listen_static as n

def build():
    spans=[(0x3befb7c+12*4,4,'event13 printer dispatch'),(0x3beed1b,0x50,'stEffectKill printer'),
        (0x3be9a40,0x3a,'kill contains only bTargetIdx'),(0x3bee854+12*4,4,'event13 decoder dispatch'),
        (0x3bee43a,0x2a,'u8 target index decode'),(0x2cc5180+12,1,'event13 consumer selector'),
        (0x2cc3c03,16,'event13 consumer call'),(0x2cc6580,0x1d9,'target lookup killer attribution and original behavior kill flag')]
    out=dict(schema='native-skill-kill-feedback-v1',saved_text_sha256=hashlib.sha256(n.DUMP).hexdigest(),
        wire=dict(tag=13,payload='u8 target index; caster/cooperator precede target array'),
        observations=['Original event13 calls target death callback with caster RID.',
        'Original consumer finds the target behavior for the cast serial and sets byte0x73 to1.',
        'HP37 and separate533 do not carry this cast-target kill event.'],
        limits=['No dedicated drinking-only event or new animation is inferred;rendering must be checked in the client.'],
        spans=[dict(va=hex(a),size=s,description=d,bytes=n.rd(a,s).hex())for a,s,d in spans])
    path=Path(__file__).with_name('native_kill_feedback_20261107.json');path.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    with path.with_suffix('.txt').open('w',encoding='utf8')as stream,contextlib.redirect_stdout(stream):
        for a,s,d in spans:
            print(d)
            if s>4:n.dis(a,s)
            else:print(hex(a),n.rd(a,s).hex())
    print(path)

if __name__=='__main__':build()
