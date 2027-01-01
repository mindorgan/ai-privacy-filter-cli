#!/usr/bin/env python3
from pathlib import Path
import sys, signal
sys.path.insert(0, str(Path(__file__).resolve().parent))
from filter_cli import main
if __name__ == "__main__":
    signal.signal(signal.SIGTERM,lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    raise SystemExit(main(["stop","antigravity",*sys.argv[1:]]))
