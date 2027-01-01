#!/usr/bin/python3
import os,sys,json,pathlib,stat,shlex
runtime=pathlib.Path(__file__).resolve().parent/"build/persistent"
endpoint=runtime/"endpoint.json"
try:
    s=endpoint.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:raise RuntimeError("Unsafe endpoint marker")
    data=json.loads(endpoint.read_text());port=data["ssh_port"]
    if not isinstance(port,int) or not 1024<=port<=65535:raise RuntimeError("Invalid local port")
    os.kill(data["vm_pid"],0)
    key=runtime/"id_ed25519";known=runtime/"known_hosts"
    for p in (key,known):
        s=p.lstat()
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:raise RuntimeError("Unsafe test SSH credential/host key file")
    cmd=["/usr/bin/ssh","-F","/dev/null","-o","BatchMode=yes","-o","IdentitiesOnly=yes",
         "-o","PreferredAuthentications=publickey","-o","PasswordAuthentication=no",
         "-o","StrictHostKeyChecking=yes","-o",f"UserKnownHostsFile={known}","-o","HostKeyAlias=aipf-persistent-vm",
         "-o","ForwardAgent=no","-o","ForwardX11=no","-o","ClearAllForwardings=yes","-i",str(key),"-p",str(port)]
    # Herdr --via requires raw stdin/stdout without a PTY. Ordinary interactive
    # terminal access requests one only when stdin is an actual terminal.
    if sys.stdin.isatty():cmd+=["-t"]
    else:cmd+=["-T"]
    cmd+=["agent@127.0.0.1"]
    remote=sys.argv[1:]
    if len(remote)==1:cmd.append(remote[0])
    elif remote:cmd.append(shlex.join(remote))
    os.execv(cmd[0],cmd)
except (OSError,ValueError,KeyError,RuntimeError) as e:
    print(f"VM SSH not available: {e}",file=sys.stderr)
    sys.exit(1)
