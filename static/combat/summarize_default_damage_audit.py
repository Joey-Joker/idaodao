from pathlib import Path
import collections,contextlib,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as n

def main():
    data=json.loads((HERE/'default_damage_lookup_callers.json').read_text())
    rows=[r for v in data['targets'].values() for r in v['callers']]
    hits=[h for r in rows for h in r['linear_pointer_candidates']]
    print('POSITIVE CONTROL',len(hits),'field accesses; damage-field matches',sum(h['damage_field'] for h in hits))
    print('OFFSETS',collections.Counter(h['skill_offset'] for h in hits))
    n.PE.parse_data_directories(directories=[1,0])
    print('EXPORTS',[(e.name.decode(errors='replace') if e.name else None,hex(n.IB+e.address)) for e in n.PE.DIRECTORY_ENTRY_EXPORT.symbols if e.name and any(s in e.name for s in (b'Server',b'Console'))])
    selected={0x4eb0910,0x4eb1c58,0x4eb1c88}
    for mod in n.PE.DIRECTORY_ENTRY_IMPORT:
        for i in mod.imports:
            if i.address in selected:print('IMPORT',hex(i.address),mod.dll.decode(),i.name.decode() if i.name else i.ordinal)
    # Full workspace inventory by exact native module suffix and relevant basename.
    candidates=[]
    for p in n.ROOT.rglob('*'):
        if p.is_file() and p.suffix.lower() in ('.dll','.exe','.fcf') and any(s in p.name.lower() for s in ('server','listen','world','scene','logic','game')):
            candidates.append(str(p.relative_to(n.ROOT)))
    print('MODULE INVENTORY',json.dumps(candidates,ensure_ascii=False))
    with (HERE/'default_damage_original_logic_native.txt').open('w',encoding='utf-8') as fp,contextlib.redirect_stdout(fp):
        n.dis(0x49e7220,0x80)
        n.dis(0x1b1fd80,0x28c)
        n.dis(0x1b23bf0,0x250)

if __name__=='__main__':main()
