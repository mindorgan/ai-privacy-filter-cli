#!/usr/bin/env python3
"""Source-tree launcher; installed aliases dispatch by invoked basename."""
from pathlib import Path
import signal
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from ai_privacy_filter.filter_cli import main
ALIASES={
    **{f'{p}-filtered': ['run',p] for p in ('claude','codex','antigravity')},
    **{f'{p}-filter-log': ['logs',p] for p in ('claude','codex','antigravity')},
    **{f'{p}-filter-stop': ['stop',p] for p in ('claude','codex','antigravity')},
    'agy-filtered': ['run','antigravity'],
    'agy-filter-log': ['logs','antigravity'],
    'agy-filter-stop': ['stop','antigravity'],
}
if __name__=='__main__':
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    raise SystemExit(main([*ALIASES.get(Path(sys.argv[0]).name,[]),*sys.argv[1:]]))
