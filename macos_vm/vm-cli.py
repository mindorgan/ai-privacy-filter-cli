#!/usr/bin/python3 -I
"""Mac shell launchers for the NIC-less VM; never fall back to a host CLI."""
import fcntl, json, os, pathlib, shlex, stat, subprocess, sys, time
LAB = pathlib.Path(__file__).resolve().parent
RUNTIME = LAB / "build/persistent"
sys.path.insert(0,str(LAB))
from share_config import manifest, guest_path, protected
NAMES = {"claude":"claude-filtered", "codex":"codex-filtered",
         "agy":"agy-filtered", "antigravity":"agy-filtered"}
PROVIDERS = {**NAMES, **{name+"-filtered": target for name,target in NAMES.items()}}
HELP = """VM launcher options (before CLI options):
  --vm-project PATH   explicitly mount one Mac project, read-only
  --vm-write          explicitly allow writing that project
  --vm-no-share       start only with the private guest workspace
  --vm-host-approvals import current user-approved host rules for this VM
  --vm-help           show these options
By default share the configured project tree and configured extras.
Project working directories map automatically. Stop before changing share configuration.
All remaining arguments go to the guest CLI; no native fallback."""

def read_endpoint():
    p=RUNTIME/"endpoint.json"
    try:s=p.lstat()
    except FileNotFoundError:return None
    if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
        raise RuntimeError("Unsafe endpoint marker.")
    d=json.loads(p.read_text())
    if d.get("mode")!="normal":
        raise RuntimeError("VM is not in normal filtered mode. Finish login or stop it first.")
    for k in ("vm_pid","proxy_pid"):
        pid=d.get(k)
        if type(pid)!=int or pid<=1: raise RuntimeError("Invalid VM endpoint.")
        os.kill(pid,0)
    return d

def parse(args):
    workspace=None; write=False; approvals=False; no_share=False
    while args:
        opt=args[0]
        if opt=="--vm-help":
            print(HELP);raise SystemExit(0)
        if opt=="--vm-project":
            if workspace is not None or len(args)<2:raise RuntimeError("--vm-project needs one path.")
            workspace=pathlib.Path(args[1]).expanduser().resolve(strict=True)
            relative=workspace.relative_to(pathlib.Path.home().resolve())
            if protected(workspace) or len(relative.parts)<2 or relative.parts[0].startswith(".") or not workspace.is_dir():
                raise RuntimeError("Refusing broad or hidden-home directory.")
            args=args[2:];continue
        if opt=="--vm-write":write=True
        elif opt=="--vm-host-approvals":approvals=True
        elif opt=="--vm-no-share":no_share=True
        else:break
        args=args[1:]
    if write and workspace is None:raise RuntimeError("--vm-write needs --vm-project.")
    if workspace and no_share:raise RuntimeError("Conflicting share options.")
    tree=None if workspace or no_share else manifest()
    return workspace,write,approvals,tree,args

def ensure_vm(workspace,write,approvals,tree):
    os.umask(0o077)
    RUNTIME.mkdir(mode=0o700,exist_ok=True)
    lock=os.open(RUNTIME/"launcher.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(lock,fcntl.LOCK_EX)
        ep=read_endpoint()
        expected=(str(workspace) if workspace else None,write,approvals,tree)
        if ep is None:
            cmd=[str(LAB/"start-vm.command")]
            if tree:cmd+=["--workspace-tree"]
            if workspace:cmd+=["--workspace",str(workspace)]
            if write:cmd+=["--workspace-write"]
            if approvals:cmd+=["--use-host-approvals"]
            print("Starting protected Linux VM...",file=sys.stderr,flush=True)
            # Detached VM supervisor owns the filter and disk lifecycle.
            fd=os.open(RUNTIME/"auto-start.log",os.O_CREAT|os.O_WRONLY|os.O_TRUNC|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,"w") as log:
                proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                                      start_new_session=True,close_fds=True,cwd=LAB)
            deadline=time.monotonic()+90
            while time.monotonic()<deadline:
                ep=read_endpoint()
                if ep is not None:break
                if proc.poll() is not None:raise RuntimeError("VM startup failed; see build/persistent/auto-start.log.")
                time.sleep(.2)
            else:raise RuntimeError("VM startup timed out; see build/persistent/auto-start.log.")
        if (ep.get("workspace"),ep.get("workspace_write"),ep.get("host_approvals"),ep.get("tree"))!=expected:
            raise RuntimeError("Active VM uses a different project or approval scope. Stop it with aipf-vm-stop when its sessions are finished.")
    finally:os.close(lock)

def main():
    name=pathlib.Path(sys.argv[0]).name
    argv=sys.argv[1:]
    if argv[:1]==["--invoked-as"]:
        if len(argv)<2:raise RuntimeError("Missing launcher name.")
        name,argv=argv[1],argv[2:]
    if name not in PROVIDERS:raise RuntimeError("Unknown VM launcher name.")
    if os.environ.get("AI_PRIVACY_FILTER_PARENT"):
        raise RuntimeError("Refusing to start a host VM from an existing protected agent.")
    workspace,write,approvals,tree,args=parse(argv)
    cwd="/workspace" if workspace else guest_path(pathlib.Path.cwd(),tree) if tree else "/data/home/workspace"
    if tree and cwd=="/data/home/workspace" and pathlib.Path.cwd().resolve()!=pathlib.Path.home().resolve():
        print("No matching Mac share for the current directory; opening the private guest workspace. Configure extra paths using aipf-vm-share.",file=sys.stderr)
    ensure_vm(workspace,write,approvals,tree)
    selected_read_only=bool(workspace and not write)
    if tree:
        for alias,spec in tree["extras"].items():
            mount="/mnt/host-extra/"+alias
            if cwd==mount or cwd.startswith(mount+"/"):selected_read_only=spec["read_only"];break
    command="cd "+shlex.quote(cwd)+" && exec env AIPF_VM_READ_ONLY="+("1" if selected_read_only else "0")+" "+shlex.join([PROVIDERS[name],*args])
    os.execv(str(LAB/"vm-ssh.sh"),[str(LAB/"vm-ssh.sh"),command])

if __name__=="__main__":
    try:main()
    except (OSError,ValueError,RuntimeError,KeyError) as e:
        print("VM CLI: "+str(e),file=sys.stderr);sys.exit(1)
