from pathlib import Path
import bisect,collections,contextlib,json,re,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
def main():
    n.PE.parse_data_directories(directories=[3])
    funcs=[(n.IB+r.struct.BeginAddress,n.IB+r.struct.EndAddress) for r in n.PE.DIRECTORY_ENTRY_EXCEPTION]
    starts=[a for a,b in funcs];hits=collections.defaultdict(list)
    pattern=re.compile(rb'\xf3[\x40-\x4f]?\x0f[\x10\x59][\x40-\x7f]([\x68\x6c])')
    for region in n.MAP['regions']:
        raw=n.DUMP[region['off']:region['off']+region['size']]
        for match in pattern.finditer(raw):
            va=region['va']+match.start();index=bisect.bisect_right(starts,va)-1
            if index>=0 and va<funcs[index][1]:hits[funcs[index]].append((va,match[1][0]))
    candidates=[(f,v) for f,v in hits.items() if {x[1] for x in v}=={0x68,0x6c}]
    with (HERE/'factor_consumer_candidates.txt').open('w',encoding='utf-8') as stream,contextlib.redirect_stdout(stream):
        for (a,b),values in candidates:
            print('CANDIDATE',hex(a),hex(b),[(hex(v),hex(o)) for v,o in values])
            if b-a<=0x2000:n.dis(a,b-a)
    print('candidate_functions',len(candidates));print([(hex(a),hex(b),len(v)) for (a,b),v in candidates])
if __name__=='__main__':main()
