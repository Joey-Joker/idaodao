"""Generate bounded all-career phase reader from already audited exact targets."""
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent

def main():
    targets = json.loads((HERE / 'rush_probe_targets.json').read_text(encoding='utf-8'))
    targets = [{k: row[k] for k in ('career', 'skill', 'behavior')} for row in targets]
    assert len({(row['career'], row['skill']) for row in targets}) == len(targets)
    assert {row['career'] for row in targets} == set(range(14))
    template = (HERE / 'read_career_cast_phases.template.js').read_text(encoding='utf-8')
    output = template.replace('__TARGETS__', json.dumps(targets, separators=(',', ':')))
    (HERE / 'read_career_cast_phases.js').write_text(output, encoding='utf-8')
    print(f'Generated {len(targets)} exact skill/behavior targets across14 careers')

if __name__ == '__main__':
    main()
