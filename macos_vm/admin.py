#!/usr/bin/env python3
"""macOS VM adapter for the existing CLI command surface."""
import argparse,collections,json,os,pathlib,subprocess,sys
LAB=pathlib.Path(__file__).resolve().parent
RUNTIME=LAB/"build/persistent"
PROVIDERS={"claude":"claude","codex":"codex","antigravity":"agy","agy":"agy"}
def status():
    p=RUNTIME/"endpoint.json"
    if not p.is_file():print("Mac VM stopped.");return 1
    d=json.loads(p.read_text())
    if d.get("mode")!="normal":print("VM in login-only mode.");return 1
    for k in ("vm_pid","proxy_pid"):
        os.kill(d[k],0)
    r=subprocess.run([str(LAB/"vm-ssh.sh"),'test "$(ls /sys/class/net)" = lo && test "$HTTPS_PROXY" = http://127.0.0.1:39145'],stdout=subprocess.DEVNULL)
    print("Mac VM normal filter: active; guest NIC absent; proxy configured." if r.returncode==0 else "Mac VM status could not be verified.")
    return r.returncode
def logs(args):
    p=argparse.ArgumentParser();p.add_argument("-n","--lines",type=int,default=50);p.add_argument("--summary",action="store_true");p.add_argument("--follow",action="store_true");a=p.parse_args(args)
    log=RUNTIME/"logs/blocked.jsonl"
    if not log.exists():print("No blocked-request log yet.");return 0
    print("Shared Mac VM log (all providers).",file=sys.stderr)
    if a.follow:return subprocess.call(["/usr/bin/tail","-n",str(max(0,a.lines)),"-F",str(log)])
    records=[]
    for path in [log.with_name(log.name+"."+str(i)) for i in (3,2,1)]+[log]:
        if path.is_file():
            for line in path.open():
                try:records.append(json.loads(line))
                except ValueError:pass
    if a.summary:
        for (host,reason),n in collections.Counter((r["host"],r["reason"]) for r in records).most_common():print(f"{n:6} {reason:<16} {host}")
    else:
        for r in collections.deque(records,maxlen=max(0,a.lines)):
            print(f"{r['time']}  {r.get('session','-'):<12} {r['method']:<9} {r['host']}{r['path']}  [{r['reason']}]")
    return 0
def main(args):
    action=args.pop(0);provider=args.pop(0) if args else "all"
    if action=="run":
        if provider not in PROVIDERS:raise RuntimeError("Unknown provider.")
        if args[:1]==["--privacy-cross-provider"]:args=args[1:]
        return subprocess.call([str(LAB/"bin"/(PROVIDERS[provider]+"-filtered")),*args])
    if action=="check":
        if provider not in PROVIDERS or args:raise RuntimeError("Specify one provider for check.")
        r=subprocess.call([str(LAB/"bin"/(PROVIDERS[provider]+"-filtered")),"--version"])
        return r or status()
    if action=="status":
        if args:raise RuntimeError("Status is for the shared VM.")
        return status()
    if action=="stop":
        if args:raise RuntimeError("The shared VM cannot stop an individual session ID; exit that CLI normally.")
        print("Stopping shared VM (all CLI sessions).")
        return subprocess.call([str(LAB/"stop-vm.command")])
    if action=="logs":return logs(args)
    raise RuntimeError("Unknown Mac VM command.")
if __name__=="__main__":
    try:sys.exit(main(sys.argv[1:]))
    except (RuntimeError,OSError,ValueError,KeyError) as e:print("Mac VM:",e,file=sys.stderr);sys.exit(1)
