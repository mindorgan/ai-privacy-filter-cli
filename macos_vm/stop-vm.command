#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
exec /usr/bin/python3 -I -B - <<'PY'
import os,json,pathlib,signal,stat,subprocess
base=pathlib.Path.cwd()/"build/persistent"
p=base/"endpoint.json"
if not p.exists():print("VM is not running.");raise SystemExit(0)
s=p.lstat()
if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:raise SystemExit("Unsafe endpoint marker; no action.")
pid=json.loads(p.read_text())["vm_pid"]
if not isinstance(pid,int) or pid<=1:raise SystemExit("Invalid VM PID; no action.")
comm=subprocess.check_output(["/bin/ps","-p",str(pid),"-o","comm="],text=True).strip()
expected=str(base.parent/"persistent-runner")
if comm!=expected:raise SystemExit("Process identity did not match the lab VM; no action.")
os.kill(pid,signal.SIGTERM)
print("Graceful VM shutdown requested.")
PY
