"""Read original flight definitions from the running owned client only."""
from pathlib import Path
import json
import sys

import capture_alternate_light_move_source as capture


def read(session, roots, buffs, name):
    capture.SKILLS = roots
    capture.BUFFS = buffs
    target = Path(__file__).with_name(session + '_' + name + '.json')
    if target.exists():
        raise FileExistsError('Original career flight capture already exists')
    try:
        result = capture.run(session)
    except (OSError, ValueError) as error:
        target.with_suffix('.error.json').write_text(str(error), encoding='utf8')
        raise
    result['schema'] = 'owned-career-flight-static-source-v1'
    with target.open('x', encoding='utf8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)


def main(session, mode='wudu'):
    if mode == 'wudu':
        read(session,[1106530,1106640,1109301,1109306],
             [18090,18091,18092,18093,18094,18095,19014,19015],'wudu_flight_source')
        return
    if mode == 'observed-control':
        read(session,[1115101],[19014],'observed_air_control_source')
        return
    if mode != 'other-careers':
        raise ValueError('Fixed career flight mode required')
    captured=Path(__file__).with_name(session+'_special_jump_jump_sources.json')
    roots={}
    for row in json.loads(captured.read_bytes())['conditions']['rows']:
        if row['id'] not in (1101021,1101031,1101041,1101042):
            continue
        for frame in row['functions']['LogicFunc']['frames']:
            careers=[int(c['arguments'][1]['value']) for c in frame['conditions'] if c['operation_name']=='IsCareer']
            children=[int(op['arguments'][2]['value']) for op in frame['operations'] if op['operation_name']=='CastSkill']
            if len(careers)==len(children)==1:
                roots.setdefault(careers[0],[]).extend(children)
    if set(roots)!=set(range(14)) or any(len(v)!=4 for v in roots.values()):
        raise ValueError('Expected four exact producer branches for all fourteen careers')
    for career, skills in sorted(roots.items()):
        if career==5:
            continue
        try:
            read(session,skills,[19014],f'career_{career}_flight_source')
        except (ValueError,OSError) as error:
            print(career,error,flush=True)


if __name__ == '__main__':
    main(*sys.argv[1:])
