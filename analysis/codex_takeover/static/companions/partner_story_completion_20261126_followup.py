"""续追原剧情完成链；复用只读解析器，保留前轮交付不变。"""
from pathlib import Path
import partner_story_completion_20261126_trace as trace

OUT = Path(__file__).with_suffix('')


if __name__ == '__main__':
    trace.OUT = OUT
    trace.main()
