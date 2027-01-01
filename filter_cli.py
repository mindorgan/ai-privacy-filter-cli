#!/usr/bin/env python3
"""Compatibility for cached v1.7 PATH shims; implementation lives in src/."""
from pathlib import Path
import runpy
runpy.run_path(str(Path(__file__).resolve().parent/'scripts'/'filter_cli.py'),run_name='__main__')
