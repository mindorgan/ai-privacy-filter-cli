#!/usr/bin/env python3
"""Persistent NIC-less CLI VM prototype, with loopback-only SSH control."""
import argparse,shlex,fcntl
import os,sys,pathlib,tempfile,shutil,socket,subprocess,time,secrets,signal,json,stat
lab=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(lab))
from login_tunnel import LoginTunnel,LOGIN_HOSTS
from share_config import manifest,protected
source=lab.parent/"src"
sys.path.insert(0,str(source))
from ai_privacy_filter.filter_cli import proxy_command,listening,stop_process,proxy_test_command,verify_proxy_command
from ai_privacy_filter.route_exceptions import load as load_routes,save as save_routes
from ai_privacy_filter.external_mcp import load as load_mcp,save as save_mcp
runtime=lab/"build/persistent"
control=runtime/"control"
disk=runtime/"data.img"
key=runtime/"id_ed25519"
known=runtime/"known_hosts"
endpoint=runtime/"endpoint.json"
def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        return s.getsockname()[1]
def ssh_args(port, *, forwarding_test=False, identity=None):
    identity=identity or key
    strict="yes" if known.is_file() and known.stat().st_size else "accept-new"
    args=["/usr/bin/ssh","-F","/dev/null","-o","BatchMode=yes","-o","ConnectTimeout=3","-o","IdentitiesOnly=yes",
            "-o","PreferredAuthentications=publickey","-o","PasswordAuthentication=no",
            "-o","ForwardAgent=no","-o","ForwardX11=no",
            "-o",f"StrictHostKeyChecking={strict}","-o",f"UserKnownHostsFile={known}",
            "-o","HostKeyAlias=aipf-persistent-vm","-i",str(identity),"-p",str(port)]
    if forwarding_test:args+=["-W","127.0.0.1:2222"]
    else:args+=["-o","ClearAllForwardings=yes"]
    return args+["agent@127.0.0.1"]
def check_ssh(port,command):
    r=subprocess.run(ssh_args(port)+[command],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=40)
    print(r.stdout.strip(),flush=True)
    return r.returncode==0
def main():
    os.umask(0o077)
    runtime.mkdir(mode=0o700,exist_ok=True)
    lock=os.open(runtime/"session.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise RuntimeError("Another VM instance owns this persistent disk")
    ap=argparse.ArgumentParser()
    ap.add_argument("--smoke",action="store_true",help="Run no-login CLI and persistence tests then shut down")
    ap.add_argument("--login",choices=("codex","claude","agy"),help="Interactive guest authentication only; closes VM after login")
    ap.add_argument("--login-probe",action="store_true",help="TLS handshake canary only, no device auth request")
    ap.add_argument("--use-host-approvals",action="store_true",help="Copy existing user-approved MCP and exact route rules into this session only")
    ap.add_argument("--initialize",action="store_true",help="Create a new sparse data disk only if one does not exist")
    ap.add_argument("--workspace-tree",action="store_true",help="Share the configured project tree and extra directories")
    ap.add_argument("--workspace",type=pathlib.Path,help="Explicit project directory; read-only unless --workspace-write")
    ap.add_argument("--workspace-write",action="store_true",help="Explicitly allow writes under the selected project")
    ap.add_argument("--workspace-test",action="store_true",help="Verify only a disposable synthetic share")
    ap.add_argument("--herdr-mac-test",action="store_true",help="Try Herdr local scratch core via the pinned SSH wrapper")
    args=ap.parse_args()
    if args.login and (args.smoke or args.workspace or args.workspace_tree or args.use_host_approvals):
        raise RuntimeError("Login session must not expose a project or host rules")
    tunnel_login=bool(args.login)
    if args.login_probe and args.login!="codex":raise RuntimeError("Login probe supports Codex identity TLS only")
    if tunnel_login and not args.login_probe:
        if not sys.stdin.isatty() or os.environ.get("AI_PRIVACY_FILTER_PARENT"):
            raise RuntimeError("Run provider login from an ordinary Mac terminal, not a protected agent")
        print("Temporary login-only end-to-end TLS tunnel to "+", ".join(sorted(LOGIN_HOSTS[args.login]))+".",flush=True)
        print("Other destinations are blocked; no project share; tunnel is removed at exit.",flush=True)
        if input("Type APPROVE to start the temporary login VM: ").strip()!="APPROVE":
            print("Declined; no VM started.")
            return 1
    workspace=None
    tree=manifest() if args.workspace_tree else None
    if tree and args.workspace:raise RuntimeError("Tree and single-project share are mutually exclusive")
    if args.workspace_write and args.workspace is None:raise RuntimeError("--workspace-write requires --workspace")
    if args.workspace:
        workspace=args.workspace.expanduser().resolve(strict=True)
        if protected(workspace):raise RuntimeError("Refusing protected filter infrastructure or broad workspace.")
        home=pathlib.Path.home().resolve()
        try:relative=workspace.relative_to(home)
        except ValueError:raise RuntimeError("Only an explicit project directory beneath the current home is supported")
        if len(relative.parts)<2 or relative.parts[0].startswith(".") or not workspace.is_dir():
            raise RuntimeError("Refusing broad, hidden-home or non-directory sharing")
        if args.workspace_test and workspace.name!="workspace-canary":raise RuntimeError("workspace-test only permits synthetic directory")
        print("Explicit project share:",workspace,"read/write" if args.workspace_write else "read-only",flush=True)
    elif args.workspace_test:raise RuntimeError("--workspace-test requires a disposable folder")
    if args.initialize:
        # Exclusive creation, never reformat an existing disk.
        fd=os.open(disk,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        try:os.ftruncate(fd,20*1024**3)
        finally:os.close(fd)
    if not disk.is_file() or disk.is_symlink():
        raise RuntimeError("Data disk missing; explicitly initialize once")
    if endpoint.exists():
        raise RuntimeError("Endpoint marker already exists; inspect lab VM before continuing")
    name_file=control/"tree-name"
    if name_file.is_symlink():raise RuntimeError("Unsafe tree name")
    name_file.unlink(missing_ok=True)
    if tree:name_file.write_text(tree["guest_name"]+"\n")
    preferences=control/"portable-preferences"
    if preferences.is_symlink():raise RuntimeError("Unsafe staged preferences")
    if preferences.exists():shutil.rmtree(preferences)
    if not tunnel_login:
        interpreter=shutil.which("python3.12")
        if not interpreter:raise RuntimeError("Python 3.12 required to project portable preferences")
        subprocess.run([str(interpreter),"-I","-B",str(lab/"stage_preferences.py"),str(preferences)],check=True)
    with tempfile.TemporaryDirectory(prefix="aipf-persist-proxy-") as raw:
        state=pathlib.Path(raw);rules=state/"rules";package=rules/"ai_privacy_filter";package.mkdir(parents=True,mode=0o700)
        for name in ("__init__.py","policy.py","filter_addon.py","metadata_scope.py","external_mcp.py","route_exceptions.py"):
            shutil.copyfile(source/"ai_privacy_filter"/name,package/name)
        (rules/"filter_addon.py").write_text("import sys\nfrom pathlib import Path\nsys.path.insert(0,str(Path(__file__).resolve().parent))\nfrom ai_privacy_filter.filter_addon import addons\n")
        logs=(state/"logs") if args.smoke else (runtime/"logs")
        logs.mkdir(mode=0o700,exist_ok=True)
        env={"PATH":os.environ["PATH"],"HOME":str(pathlib.Path.home()),"LANG":"en_US.UTF-8",
             "UV_OFFLINE":"1","AI_FILTER_PROVIDER":"cross-provider","AI_FILTER_SESSION_ID":secrets.token_hex(16),
             "AI_FILTER_BLOCK_LOG":str(logs/"blocked.jsonl")}
        policy={"codex":"chatgpt","claude":"claude","agy":"antigravity"}.get(args.login,"cross-provider")
        env["AI_FILTER_PROVIDER"]=policy
        if args.use_host_approvals:
            route=rules/"route-rules.json";mcp=rules/"mcp-rules.json"
            save_routes(load_routes(),route);save_mcp(load_mcp(),mcp)
            env["AI_FILTER_ROUTE_SNAPSHOT"]=str(route);env["AI_FILTER_EXTERNAL_MCP_SNAPSHOT"]=str(mcp)
            print("Using existing explicitly approved host rules as an immutable session snapshot",flush=True)
        proxyport=free_port(); sshport=free_port()
        ca_public=control/"proxy-ca.pem"
        if ca_public.exists():
            raise RuntimeError("Unexpected stale lab public certificate")
        proxy=vm=None
        tunnel=None
        success=False
        try:
            if tunnel_login:
                tunnel=LoginTunnel(proxyport,args.login)
                tunnel.verify_denies()
                tunnel.report_denies=True
                proxy=tunnel
                # Guest keeps the real public CA store; no MITM private CA
                # exists or is copied in a login-only tunnel session.
                ca_public.touch(mode=0o600)
            else:
                with (state/"proxy-start.log").open("w") as out:
                    proxy=subprocess.Popen(proxy_command(proxyport,state),env=env,stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
                ca=state/"mitmproxy-ca-cert.pem"
                for _ in range(120):
                    if proxy.poll() is not None:
                        raise RuntimeError("isolated proxy failed: "+(state/"proxy-start.log").read_text()[-700:])
                    if ca.is_file() and listening(proxyport):break
                    time.sleep(.2)
                else:raise RuntimeError("isolated proxy readiness timed out")
                verify_proxy_command(proxy_test_command(proxyport,ca,policy))
                print("PASS host privacy proxy path-level self-test",flush=True)
                shutil.copyfile(ca,ca_public)
            with (runtime/"vm.log").open("w") as log:
                vm=subprocess.Popen([str(lab/"build/persistent-runner"),str(lab/"assets/Image"),
                    str(lab/"build/persistent.cpio.gz"),str(lab/"assets/modloop-virt"),str(disk),str(control),
                    str(proxyport),str(sshport),"initialize" if args.initialize else "reuse"]+
                    (["--workspace-tree",json.dumps(tree)] if tree else ([str(workspace),"rw" if args.workspace_write else "ro"] if workspace else [])),
                    cwd=lab,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            for _ in range(120):
                if vm.poll() is not None:
                    raise RuntimeError("VM exited before SSH: "+(runtime/"vm.log").read_text()[-1800:])
                if "Server listening on 127.0.0.1 port 2222" in (runtime/"vm.log").read_text():break
                time.sleep(.5)
            else:raise RuntimeError("Guest SSH did not start")
            for attempt in range(3):
                r=subprocess.run(ssh_args(sshport)+["printf 'AIPF-SSH-READY'"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=8)
                if r.returncode==0 and r.stdout=="AIPF-SSH-READY":break
                print("SSH attempt:",r.returncode,r.stderr.strip()[:350],repr(r.stdout[:150]),flush=True)
                time.sleep(2)
            else:raise RuntimeError("Guest authentication failed: "+(runtime/"vm.log").read_text()[-1500:])
            bind=subprocess.run(["/usr/sbin/lsof","-nP","-a","-p",str(vm.pid),f"-iTCP:{sshport}","-sTCP:LISTEN"],text=True,capture_output=True,timeout=5)
            if bind.returncode!=0 or f"127.0.0.1:{sshport} (LISTEN)" not in bind.stdout or f"*:{sshport}" in bind.stdout:
                raise RuntimeError("Could not independently verify host SSH loopback-only binding")
            print("PASS host SSH bound only to 127.0.0.1",flush=True)
            # Publish a complete endpoint atomically while holding session.lock.
            fd, pending=tempfile.mkstemp(prefix="endpoint-",dir=runtime)
            with os.fdopen(fd,"w") as f:
                json.dump({"ssh_port":sshport,"vm_pid":vm.pid,
                           "proxy_pid":os.getpid() if tunnel else proxy.pid,
                           "mode":"login" if tunnel else "normal",
                           "workspace":str(workspace) if workspace else None,
                           "tree":tree,
                           "workspace_write":bool(args.workspace_write),
                           "host_approvals":bool(args.use_host_approvals)},f)
            os.replace(pending,endpoint)
            print("HOST: private loopback SSH ready",flush=True)
            if args.login_probe:
                probe="timeout 12 openssl s_client -brief -proxy 127.0.0.1:39145 -connect auth.openai.com:443 -servername auth.openai.com -CAfile /etc/aipf/ca-bundle.pem -verify_return_error </dev/null 2>&1"
                r=subprocess.run(ssh_args(sshport)+[probe],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=18)
                ok="Verification: OK" in r.stdout
                print("PASS end-to-end public TLS verification from guest" if ok else "FAIL public TLS handshake",flush=True)
                if not ok:print(r.stdout[-500:])
                return 0 if ok else 1
            if args.login:
                print("Complete provider authentication in this terminal. Do not share codes or tokens.",flush=True)
                login={"codex":"codex login --device-auth","claude":"claude auth login","agy":"agy login --no-browser"}[args.login]
                login_cmd=ssh_args(sshport);login_cmd.insert(-1,"-t")
                result=subprocess.call(login_cmd+[login])
                print("Login command exit:",result,flush=True)
                if args.login=="agy" and result==0:
                    status=subprocess.run(ssh_args(sshport)+["agy login --status"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    print("Antigravity persisted authentication status:", "PASS" if status.returncode==0 else "FAIL",flush=True)
                    if status.returncode!=0:return 1
                return result
            if not args.smoke:
                print("Persistent VM prototype running. Use ./vm-ssh.sh or ./vm-herdr.sh from another terminal.",flush=True)
                print("Ctrl+C stops this isolated VM. No existing CLI configuration changed.",flush=True)
                while vm.poll() is None and proxy.poll() is None:time.sleep(.5)
                if proxy.poll() is not None and vm.poll() is None:
                    raise RuntimeError("Privacy proxy stopped; closing guest, no unfiltered fallback")
                return 0
            command=r'''set -e; id; printf 'guest network: '; ls /sys/class/net;
test "$HTTPS_PROXY" = http://127.0.0.1:39145 && test "$https_proxy" = "$HTTPS_PROXY" && test -r "$CODEX_CA_CERTIFICATE";
echo "PASS SSH delivered proxy and CA environment";
codex --version; claude --version; hc --version;
mkdir -p "$HOME/workspace" "$HOME/outside";
printf synthetic > "$HOME/workspace/read.txt";
cd "$HOME/workspace";
bwrap --unshare-net --ro-bind / / /bin/true && echo "PASS guest Bubblewrap";
codex sandbox -P :workspace -C "$PWD" -- /bin/bash -c 'test "$(cat read.txt)" = synthetic && printf synthetic > inside-write.txt && if printf bad > "$HOME/outside/denied.txt" 2>/dev/null; then echo FAIL-outside-write; exit 1; else echo "PASS native Codex workspace read/write and outside-write denied"; fi';
hc exec "printf HERDR-REMOTE-CANARY";
if [ -f "$HOME/persist-canary" ]; then echo; echo "PASS persistent data from earlier boot"; cat "$HOME/persist-canary"; else printf "persistent-synthetic\n" > "$HOME/persist-canary"; echo; echo "PASS persistent data marker created"; fi;
sync'''
            success=check_ssh(sshport,command)
            if not success:return 1
            if (control/"agy-linux-arm64.tar.gz").exists():
                if not check_ssh(sshport,'aipf-glibc /usr/bin/getconf GNU_LIBC_VERSION; agy --version'):
                    print("FAIL Antigravity glibc runtime",flush=True);return 1
                print("PASS Antigravity in glibc userland",flush=True)
                if check_ssh(sshport,'aipf-glibc /bin/bash -c "codex --version && claude --version && agy --version"'):
                    print("PASS cross-provider CLI binaries inside glibc userland",flush=True)
                else:print("PARTIAL cross-provider binaries inside glibc userland",flush=True)
                nested=r"""cd "$HOME/workspace"; aipf-glibc codex sandbox -P :workspace -C "$PWD" -- /bin/bash -c 'test "$(cat read.txt)" = synthetic && printf synthetic > glibc-codex.txt && ! (printf bad > "$HOME/outside/glibc-denied.txt")'"""
                if check_ssh(sshport,nested):print("PASS nested Codex native sandbox from glibc userland",flush=True)
                else:print("PARTIAL nested Codex native sandbox from glibc userland",flush=True)
            if args.workspace_test:
                expected="writable" if args.workspace_write else "read-only"
                check=r"""set -e; ls -ldn /workspace; test "$(cat /workspace/read.txt)" = synthetic; if test -r /workspace/outside-link; then echo FAIL-share-escape; exit 1; fi; """
                if args.workspace_write:
                    check+="printf synthetic > /workspace/guest-write.txt"
                else:
                    check+="if printf bad > /workspace/guest-write.txt 2>/dev/null; then exit 1; fi"
                if not check_ssh(sshport,check):print("FAIL selected project share "+expected,flush=True);return 1
                if args.workspace_write and (workspace/"guest-write.txt").read_text()!="synthetic":return 1
                if (control/"agy-linux-arm64.tar.gz").exists():
                    glibc=r"""aipf-glibc /bin/bash -c 'test "$(cat /workspace/read.txt)" = synthetic && ! test -r /workspace/outside-link'"""
                    if not check_ssh(sshport,glibc):print("FAIL glibc project visibility",flush=True);return 1
                    if args.workspace_write:
                        if not check_ssh(sshport,"aipf-glibc /bin/bash -c 'printf synthetic > /workspace/glibc-write.txt'"):return 1
                        if (workspace/"glibc-write.txt").read_text()!="synthetic":return 1
                    print("PASS glibc same project scope",flush=True)
                if not args.workspace_write and (workspace/"guest-write.txt").exists():return 1
                print("PASS selected project share "+expected+", no sibling canary access",flush=True)
            wrapper=subprocess.run([str(lab/"vm-ssh.sh"),"hc --version"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=10)
            print(wrapper.stdout.strip(),flush=True)
            if wrapper.returncode or "hc 0.1.23" not in wrapper.stdout:raise RuntimeError("Pinned SSH wrapper failed")
            print("PASS user-facing pinned SSH wrapper",flush=True)
            telemetry=r"""printf 'POST /backend-api/wham/analytics-events/events HTTP/1.1\r\nHost: chatgpt.com\r\nContent-Length: 0\r\nConnection: close\r\n\r\n' | timeout 8 openssl s_client -quiet -proxy 127.0.0.1:39145 -connect chatgpt.com:443 -servername chatgpt.com -CAfile /etc/aipf/proxy-ca.pem -verify_return_error 2>/dev/null | grep -E 'HTTP/[0-9.]+ 403'"""
            if not check_ssh(sshport,telemetry):raise RuntimeError("Guest HTTPS telemetry canary failed")
            print("PASS persistent VM HTTPS telemetry denied",flush=True)
            # Two different SSH connections; a live PTY must stay available.
            start=check_ssh(sshport, 'hc run --bg --name aipf-pty-canary "printf HERDR-PTY-CANARY; sleep 25"')
            time.sleep(1)
            result=subprocess.run(ssh_args(sshport)+["hc read aipf-pty-canary --lines 10"],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=15)
            print(result.stdout.strip(),flush=True)
            retained=start and result.returncode==0 and "HERDR-PTY-CANARY" in result.stdout
            print("PASS Herdr terminal survived separate SSH connections" if retained else "FAIL Herdr PTY persistence",flush=True)
            subprocess.run(ssh_args(sshport)+["hc kill aipf-pty-canary; hc rm aipf-pty-canary"],timeout=15,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if args.herdr_mac_test:
                print("HOST: testing an isolated local Herdr Core via pinned guest SSH",flush=True)
                with tempfile.TemporaryDirectory(prefix="aipf-hc-") as temp:
                    home=pathlib.Path(temp)
                    for sub in ("xdg-config","xdg-state","xdg-run"): (home/sub).mkdir(mode=0o700)
                    env_hc={"PATH":str(runtime/"mac-herdr")+":/usr/bin:/bin:/usr/sbin:/sbin","HOME":str(home),
                            "SHELL":"/bin/sh","LANG":"en_US.UTF-8","HC_SESSION":"lab"+secrets.token_hex(3),
                            "XDG_CONFIG_HOME":str(home/"xdg-config"),"XDG_STATE_HOME":str(home/"xdg-state"),
                            "XDG_RUNTIME_DIR":str(home/"xdg-run"),"HC_SOCKET":str(home/"hc.sock")}
                    profile='(version 1)(allow default)(deny network-outbound)(allow network-outbound (remote tcp "localhost:%d"))'%sshport
                    cmd=["/usr/bin/sandbox-exec","-p",profile,str(runtime/"mac-herdr/hc")]
                    try:
                        add=subprocess.run(cmd+["machine","add","--name","aipfvm","--via",shlex.quote(str(lab/"vm-ssh.sh"))],
                                           env=env_hc,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=20)
                        print(add.stdout.strip()[:1000],flush=True)
                        if add.returncode==0:
                            remote=subprocess.run(cmd+["exec","--on","aipfvm","printf MAC-HERDR-VIA-CANARY"],
                                                  env=env_hc,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=20)
                            print(remote.stdout.strip()[:1000],flush=True)
                            print("PASS Mac Herdr Core over pinned VM SSH" if remote.returncode==0 and "MAC-HERDR-VIA-CANARY" in remote.stdout else "FAIL/PARTIAL Mac Herdr Core connection",flush=True)
                        else: print("Mac Herdr isolated host test blocked; direct guest Herdr over SSH remains verified",flush=True)
                    finally:
                        try:subprocess.run(cmd+["server","stop"],env=env_hc,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=8)
                        except subprocess.TimeoutExpired:pass
            deny=subprocess.run(ssh_args(sshport,forwarding_test=True),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=8)
            forward_denied=deny.returncode!=0 and ("prohibited" in deny.stderr or "open failed" in deny.stderr)
            print("PASS SSH forwarding forbidden" if forward_denied else "FAIL/PARTIAL SSH forwarding check",flush=True)
            with tempfile.TemporaryDirectory(prefix="aipf-wrong-ssh-") as temp:
                wrong=pathlib.Path(temp)/"wrongkey"
                subprocess.run(["/usr/bin/ssh-keygen","-q","-t","ed25519","-N","","-f",str(wrong)],check=True)
                denial=subprocess.run(ssh_args(sshport,identity=wrong)+["true"],text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=8)
                key_denied=denial.returncode!=0 and "Permission denied" in denial.stderr
                print("PASS unrelated SSH key denied" if key_denied else "FAIL/PARTIAL SSH key check",flush=True)
            return 0 if retained and forward_denied and key_denied else 1
        finally:
            endpoint.unlink(missing_ok=True)
            if vm and vm.poll() is None:
                vm.terminate()
                try:vm.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    vm.kill();vm.wait()
                    print("WARNING guest stop timed out",flush=True)
            if tunnel:tunnel.close()
            else:stop_process(proxy,group=True)
            ca_public.unlink(missing_ok=True)
            name_file.unlink(missing_ok=True)
            if preferences.is_dir() and not preferences.is_symlink():shutil.rmtree(preferences)
            print("HOST: VM and disposable proxy stopped; persistent disk retained",flush=True)

if __name__=="__main__":
    try:sys.exit(main())
    except KeyboardInterrupt:sys.exit(130)
    except RuntimeError as e:print("ERROR:",e,file=sys.stderr);sys.exit(1)
