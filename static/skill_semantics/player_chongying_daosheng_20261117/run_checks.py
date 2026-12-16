from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from static.skill_semantics.player_daosheng_20261117 import run_checks
run_checks.OUT=Path(__file__).resolve().parent
if __name__=='__main__':run_checks.main()
