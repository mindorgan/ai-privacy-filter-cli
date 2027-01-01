#!/usr/bin/python3 -I
import os,sys,pathlib,argparse
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from share_config import load_extras,save_extras,safe_extra,manifest,save_root,read_root
def main():
    p=argparse.ArgumentParser(description="Configure additional Mac directories for the isolated VM")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("list")
    root=sub.add_parser("root");root.add_argument("path")
    add=sub.add_parser("add");add.add_argument("path");add.add_argument("--read-only",action="store_true")
    rm=sub.add_parser("remove");rm.add_argument("path")
    a=p.parse_args()
    if a.cmd=="list":
        m=manifest()
        for name,v in m["projects"].items():print(v["path"],"-> ~/"+m["guest_name"]+"/"+name,"(rw)")
        for name,v in m["extras"].items():print(v["path"],"-> /mnt/host-extra/"+name,"(ro)" if v["read_only"] else "(rw)")
        return
    if not sys.stdin.isatty() or os.environ.get("AI_PRIVACY_FILTER_PARENT"):raise ValueError("Run in an ordinary Mac terminal for manual approval")
    if a.cmd=="root":
        print("All eligible immediate project directories will be shared read/write. Filter infrastructure excluded.")
        if input("Type SHARE to approve the new project root: ").strip()!="SHARE":raise ValueError("Not approved")
        print("Saved project root:",save_root(a.path));print("Stop the current VM after active sessions finish to apply.");return
    items=load_extras()
    path=safe_extra(a.path)
    if a.cmd=="add":
        if any(path.is_relative_to(q) or q.is_relative_to(path) for q,_ in items):raise ValueError("Already shared or overlaps another path")
        print(f"Share {path} with VM ({'read-only' if a.read_only else 'read/write'})?")
        if input("Type SHARE to approve: ").strip()!="SHARE":raise ValueError("Not approved")
        items.append((path,a.read_only))
    else:
        if not any(q==path for q,_ in items):raise ValueError("Not an extra share")
        if input(f"Remove share {path}? Type REMOVE: ").strip()!="REMOVE":raise ValueError("Not approved")
        items=[(q,ro) for q,ro in items if q!=path]
    save_extras(items)
    print("Saved. Stop the VM after finishing active sessions; changes take effect on next launch.")
if __name__=="__main__":
    try:main()
    except (OSError,ValueError,KeyError) as e:print("VM shares:",e,file=sys.stderr);sys.exit(1)
