"""Owned fixed215 Buff extra CategoryArray read; only --session; <=512KiB/10s."""
from pathlib import Path
import argparse,hashlib,json,types
import read_entry_buff_conditions as original
from static.combat.extra_buff_category_reader import read_extra_categories,load_source,LIMIT,SOURCE
HERE=Path(__file__).resolve().parent
PROOF=HERE/'static/combat/native_buff_category_proof.json'

class BoundedRead(original.BoundedRead):
    def __call__(self,address,size):
        if type(size)is not int or self.bytes_read+size>LIMIT:raise ValueError('Extra-category aggregate512KiB RPM budget')
        return super().__call__(address,size)

def sources(ignored):
    paths=[Path(__file__),HERE/'static/combat/extra_buff_category_reader.py',PROOF,
        SOURCE,HERE/'read_entry_buff_conditions.py',
        HERE/'read_tiger_tail_skill_conditions.py',HERE/'static/combat/gaibang_skill_lookup_native.json']
    return {str(p.relative_to(HERE)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}

def capture(rd,base,proof,exe_hash,ignored):
    checked=original.validate_code_guards(rd,base,proof,exe_hash);p=json.loads(PROOF.read_bytes())
    def extra_guards():
        for g in p['guards']:
            if rd(base+int(g['va'],16)-0x400000,g['size'])!=bytes.fromhex(g['bytes']):raise ValueError('Native CategoryArray code guard changed')
    extra_guards();data=read_extra_categories(rd,base);extra_guards();original.validate_code_guards(rd,base,proof,exe_hash)
    return dict(conditions=data,native_lookup_code_guards=checked,category_code_guards=[g['va']for g in p['guards']])

def run(token):
    original.validate_session(token);load_source()
    ns=dict(original.run.__globals__);ns.update(capture=capture,source_hashes=sources,BoundedRead=BoundedRead,MAX_BYTES=LIMIT)
    runner=types.FunctionType(original.run.__code__,ns,'run_fixed215_extra_categories',original.run.__defaults__)
    result=runner(token);result['schema']='owned-fixed215-extra-buff-categories-v1';return result

def output_paths(token):
    original.validate_session(token);p=HERE/'static/combat'/(token+'_extra_buff_categories.json');return p,p.with_suffix('.error.json')

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--session',required=True);a=p.parse_args(argv);out,error=output_paths(a.session)
    if out.exists()or error.exists():raise FileExistsError('Extra-category capture already exists; no overwrite/retry')
    try:result=run(a.session)
    except Exception as exc:
        with error.open('x',encoding='utf8')as f:json.dump(dict(read_only=True,session=a.session,error=repr(exc)[:4096]),f,indent=2)
        raise
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(out)

if __name__=='__main__':main()
