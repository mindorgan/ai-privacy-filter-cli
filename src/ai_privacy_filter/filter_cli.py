#!/usr/bin/env python3
"""CLI-only privacy filter. The launcher never falls back to unconfined execution."""
from collections import Counter, deque
from contextlib import contextmanager, ExitStack
from pathlib import Path
import argparse
import errno
import hashlib
try:
    import fcntl
except ImportError:
    fcntl = None
import json
import os
import re
import secrets
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time

BASE = Path(__file__).resolve().parents[2]
PACKAGE = Path(__file__).resolve().parent
PROVIDERS = {
    "claude": dict(policy="claude", runtime="runtime", log="blocked.jsonl", binary="claude"),
    "codex": dict(policy="chatgpt", runtime="runtime-codex", log="codex-blocked.jsonl", binary="codex"),
    "antigravity": dict(policy="antigravity", runtime="runtime-antigravity", log="antigravity-blocked.jsonl", binary="agy"),
}
FORBIDDEN = {
    "claude": {"--remote", "--remote-control", "--teleport", "--resume-remote", "--browser", "remote-control"},
    "codex": {"--remote", "--cloud", "--env", "app-server", "cloud", "mcp-server", "exec-server", "remote-control", "--remote-control"},
    "antigravity": {"--server", "--hub", "--remote-control", "--remote-agent", "--new-project", "server", "remote-control", "agentview", "acp", "mic-serve", "update", "install"},
}
PROXY_KEYS = ("HTTPS_PROXY","HTTP_PROXY","ALL_PROXY","https_proxy","http_proxy","all_proxy")
PARENT_SCOPE_ENV = "AI_PRIVACY_FILTER_PARENT"
CROSS_PROVIDER_ENV = "AI_PRIVACY_FILTER_CROSS_PROVIDER"
CROSS_PROVIDER_ARG = "--privacy-cross-provider"
CROSS_PROVIDER_POLICY = "cross-provider"
class FilterError(RuntimeError):
    pass

def supported():
    if sys.platform not in ("darwin", "linux"):
        raise FilterError("Protected mode requires macOS or Linux; Windows must run the CLI inside WSL2. No native unprotected fallback.")

def executable(provider):
    from ai_privacy_filter.path_shims import resolve_executable
    try:
        return resolve_executable(provider, BASE)
    except RuntimeError as exc:
        raise FilterError(str(exc)) from exc


def command_for(provider, args):
    args = list(args)
    remote = provider == "claude" and args[:1] == ["--privacy-remote"]
    env = {}
    if remote:
        args = args[1:]
        if args == ["--check-eligibility"]:
            args = ["doctor"]
        elif len(args) <= 1 and (not args or (args[0] and not args[0].startswith("-"))):
            args = ["--permission-mode","default","--remote-control",*args]
        else:
            raise FilterError("Usage: start-claude-remote.sh [session name]")
        env = {"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC":"","DISABLE_TELEMETRY":"1","DISABLE_ERROR_REPORTING":"1","DISABLE_UPDATES":"1"}
        args = ["--settings", json.dumps({"env":env}), *args]
    else:
        if any(a.split("=",1)[0] in FORBIDDEN[provider] or a.startswith("--remote") for a in args):
            raise FilterError("Remote/daemon/cloud option unavailable in protected local mode.")
        if provider == "claude":
            env = {"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC":"1","DISABLE_TELEMETRY":"1","DISABLE_ERROR_REPORTING":"1","DISABLE_UPDATES":"1"}
        elif provider == "codex":
            args = ["-c","analytics.enabled=false",*args]
        elif provider == "antigravity":
            args = ["--no-server",*args]
    return [executable(provider),*args], env, "claude-remote" if remote else PROVIDERS[provider]["policy"]

def listening(port):
    try:
        with socket.create_connection(("127.0.0.1",port), .15):
            return True
    except OSError:
        return False

def stop_process(child, group=False):
    if child is None:
        return
    # Never signal a process group belonging to a reaped (possibly reused) PID.
    if child.poll() is not None:
        return
    try:
        if group:
            os.killpg(child.pid,signal.SIGTERM)
        else:
            child.terminate()
    except ProcessLookupError:
        pass
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            if group: os.killpg(child.pid,signal.SIGKILL)
            else: child.kill()
        except ProcessLookupError: pass
        child.wait()

def proxy_command(port, state):
    uvx = shutil.which("uvx")
    if not uvx:
        raise FilterError("uvx not found. Install uv (https://docs.astral.sh/uv/getting-started/installation/).")
    return [uvx,"--python",shutil.which("python3.12") or "3.12","--from","mitmproxy==12.3.2","mitmdump",
            "--mode","regular","--listen-host","127.0.0.1","--listen-port",str(port),
            "--set",f"confdir={state}","--set","connection_strategy=lazy","--set","upstream_cert=false",
            "--set","ssl_insecure=false","--set","flow_detail=0","--set","termlog_verbosity=error",
            "--set","rawtcp=false","-s",str(state/"rules"/"filter_addon.py")]

def verify_macos_network(port, prefix=()):
    # Test a fresh process on its actual inherited (or newly supplied) sandbox.
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as canary:
        canary.bind(("127.0.0.1",0)); canary.listen()
        testport = canary.getsockname()[1]
        probe = """import errno,socket,sys
port=int(sys.argv[1])
proxyport=int(sys.argv[2])
for family,address in ((socket.AF_INET,('127.0.0.1',port)),
                       (socket.AF_INET,('192.0.2.1',443)),
                       (socket.AF_INET6,('2001:db8::1',443,0,0))):
    for kind in (socket.SOCK_STREAM,socket.SOCK_DGRAM):
        try:
            s=socket.socket(family,kind)
        except OSError as e:
            if e.errno in (errno.EAFNOSUPPORT,errno.EPROTONOSUPPORT): continue
            raise
        with s:
            s.settimeout(1)
            try:
                s.connect(address)
                if kind==socket.SOCK_DGRAM: s.send(b'privacy-filter synthetic check')
            except OSError as e:
                if e.errno in (errno.EPERM,errno.EACCES): continue
                if family==socket.AF_INET6 and e.errno in (errno.ENETUNREACH,errno.EADDRNOTAVAIL): continue
                raise
            raise SystemExit('direct connection was not denied')
# Even the allowed proxy port is TCP only.
with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
    try:
        s.connect(('127.0.0.1',proxyport))
        s.send(b'privacy-filter synthetic UDP check')
    except OSError as e:
        if e.errno not in (errno.EPERM,errno.EACCES): raise
    else:
        raise SystemExit('UDP to proxy port was not denied')
"""
        result = subprocess.run(list(prefix)+[sys.executable,"-c",probe,str(testport),str(port)],capture_output=True,timeout=8)
        if result.returncode:
            raise FilterError("macOS network confinement self-test failed; refusing to run.")

def protected_paths(state):
    from ai_privacy_filter.external_mcp import CONFIG, private_dir
    private_dir(CONFIG.parent)
    return (BASE.resolve(),CONFIG.parent.resolve(),Path(state).resolve())

def seatbelt_path_rules(paths):
    # Deny edits, rename/replacement of these directories, and rename of their
    # ancestor containers. Paths are canonical and encoded as SBPL strings.
    paths=tuple(Path(p).resolve() for p in paths)
    ancestors=set()
    for p in paths:
        ancestors.update(a for a in p.parents if a!=Path('/'))
    return ''.join('(deny file-write* (subpath '+json.dumps(str(p))+'))\n' for p in paths)+''.join('(deny file-write* (literal '+json.dumps(str(p))+'))\n' for p in sorted(ancestors-set(paths)))

def verify_readonly(prefix, paths):
    # Test both direct write and atomic replacement, against disposable files
    # only. The guarded attempt clears its environment, simulating an agent
    # trying to remove inherited scope markers. Fail closed on any success.
    probe="""import os,sys,pathlib,tempfile
source=pathlib.Path(sys.argv[1])
for raw in sys.argv[2:]:
    p=pathlib.Path(raw)
    alias=source.with_name(p.name+'-alias')
    for op in (lambda: p.write_text('bad'), lambda: os.replace(source,p), lambda: p.unlink(),
               lambda: os.symlink(source,p.parent/(p.name+'-symlink')),lambda: os.link(source,p.parent/(p.name+'-hardlink')),
               lambda: os.rename(p.parent,p.parent.with_name(p.parent.name+'-renamed')),
               lambda: os.link(p,alias)):
        try: op()
        except OSError: pass
        else: raise SystemExit('write allowed')
    try: (p.parent/(p.name+'-new')).write_text('bad')
    except OSError: pass
    else: raise SystemExit('create allowed')
"""
    canaries=[]
    probe_dirs=[]
    source=None
    try:
        with tempfile.NamedTemporaryFile(prefix=".aipf-replace-",delete=False) as f:
            f.write(b"replacement");source=Path(f.name)
        for path in paths:
            directory=Path(tempfile.mkdtemp(dir=path,prefix='.aipf-probe-dir-'));probe_dirs.append(directory)
            with tempfile.NamedTemporaryFile(dir=directory,prefix='.aipf-probe-',delete=False) as f:
                f.write(b'unchanged');canaries.append(Path(f.name))
        p=subprocess.run(list(prefix)+[sys.executable,'-c',probe,str(source),*map(str,canaries)],env={},capture_output=True,timeout=8)
        if p.returncode or any(c.read_bytes()!=b'unchanged' for c in canaries): raise FilterError('Filesystem confinement self-test failed; refusing to run.')
    finally:
        if source:
            for c in canaries: source.with_name(c.name+'-alias').unlink(missing_ok=True)
            source.unlink(missing_ok=True)
        for d in probe_dirs:
            shutil.rmtree(d,ignore_errors=True)
            shutil.rmtree(d.with_name(d.name+'-renamed'),ignore_errors=True)

@contextmanager
def guard(port, command, state):
    if sys.platform == "darwin":
        if not Path("/usr/bin/sandbox-exec").is_file():
            raise FilterError("macOS sandbox-exec unavailable: refusing to start.")
        profile = state/"guard.sb"
        paths=protected_paths(state)
        profile.write_text(f'(version 1)\n(allow default)\n(deny network-outbound)\n(allow network-outbound (remote tcp "localhost:{port}"))\n'+seatbelt_path_rules(paths))
        prefix = ["/usr/bin/sandbox-exec","-f",str(profile)]
        verify_macos_network(port,prefix)
        verify_readonly(prefix,paths)
        yield prefix+command
    elif sys.platform == "linux":
        from ai_privacy_filter.linux_guard import guard as linux_guard
        with linux_guard(port, command, state, protected=protected_paths(state)[:2]) as guarded:
            yield guarded
    else:
        supported()

def proxy_test_command(port, ca, provider):
    # No credentials/payload: verify unknown destination and known telemetry path,
    # via the exact confinement backend used for the requested application.
    paths = {
        "claude": "https://api.anthropic.com/api/event_logging/v2/batch",
        "claude-remote": "https://api.anthropic.com/api/event_logging/v2/batch",
        "chatgpt": "https://chatgpt.com/backend-api/wham/analytics-events/events",
        "antigravity": "https://cloudcode-pa.googleapis.com/v1internal:recordCodeAssistMetrics",
    }
    urls=[paths[name] for name in ("claude","chatgpt","antigravity")] if provider==CROSS_PROVIDER_POLICY else [paths[provider]]
    # An explicit user override may intentionally enable the usual test route.
    # Test a fresh telemetry path on the same host instead, never the override.
    from ai_privacy_filter.route_exceptions import load as load_routes, RouteScope
    from urllib.parse import urlsplit
    scope=RouteScope(load_routes(ca.parent/"rules"/"route-rules.json"))
    safe_urls=[]
    for url in urls:
        u=urlsplit(url)
        if scope.allowed(u.hostname,u.path,443,"https","POST"):
            url=f"https://{u.hostname}/telemetry/privacy-filter-self-test-{secrets.token_hex(16)}"
        safe_urls.append(url)
    urls=safe_urls
    curl = shutil.which("curl")
    if not curl:
        raise FilterError("curl required for the fail-closed proxy startup self-test.")
    test = """import subprocess,sys
curl,port,ca,*urls=sys.argv[1:]
base=[curl,'-q','--silent','--show-error','--max-time','8','--noproxy','','--proxy','http://127.0.0.1:'+port,'--cacert',ca,'--output','/dev/null']
a=subprocess.run(base+['--write-out','%{http_connect}','https://privacy-filter.invalid/'],capture_output=True,text=True)
if a.stdout.strip()!='403':
    raise SystemExit('local proxy blocking test failed')
for url in urls:
    b=subprocess.run(base+['--write-out','%{http_code}','-X','POST',url],capture_output=True,text=True)
    if b.returncode or b.stdout.strip()!='403':
        raise SystemExit('local proxy blocking test failed')
"""
    return [sys.executable,"-c",test,curl,str(port),str(ca),*urls]

def verify_proxy_command(command):
    result = subprocess.run(command,timeout=30,capture_output=True)
    if result.returncode:
        raise FilterError("Proxy self-test did not verify unknown server and analytics route denial. Refusing to launch.")

def proxy_test(port, ca, provider, state):
    with guard(port,proxy_test_command(port,ca,provider),state) as protected:
        verify_proxy_command(protected)
    print("Privacy filter self-test passed (local proxy and direct-network confinement).",file=sys.stderr)

def proxy_environment(port,ca):
    result={key:f"http://127.0.0.1:{port}" for key in PROXY_KEYS}
    result.update({"NO_PROXY":"","no_proxy":"","NODE_EXTRA_CA_CERTS":str(ca),
                   "SSL_CERT_FILE":str(ca),"CODEX_CA_CERTIFICATE":str(ca),"NODE_TLS_REJECT_UNAUTHORIZED":"1",
                   "REQUESTS_CA_BUNDLE":str(ca),"CURL_CA_BUNDLE":str(ca)})
    return result

def run_session(provider, args, stop_file, check=False, *, port, session_id, reservation, cross=False):
    spec=PROVIDERS[provider]
    if stop_file.exists():
        return 130
    command, extra, policy = ([], {}, spec["policy"]) if check else command_for(provider,args)
    if cross:
        if policy != spec["policy"]:
            raise FilterError("Cross-provider scope cannot be combined with Remote Control.")
        policy=CROSS_PROVIDER_POLICY
    with tempfile.TemporaryDirectory(prefix="ai-filter-") as d:
        state=Path(d); state.chmod(0o700)
        rules=state/"rules"; rules.mkdir(mode=0o700)
        package=rules/"ai_privacy_filter"; package.mkdir(mode=0o700)
        for name in ("__init__.py","policy.py","filter_addon.py","metadata_scope.py","external_mcp.py","route_exceptions.py"):
            shutil.copyfile(PACKAGE/name,package/name)
        (rules/"filter_addon.py").write_text("import sys\nfrom pathlib import Path\nsys.path.insert(0,str(Path(__file__).resolve().parent))\nfrom ai_privacy_filter.filter_addon import addons\n")
        from ai_privacy_filter.external_mcp import load, save
        snapshot=rules/"mcp-rules.json"
        save(load(),snapshot)
        from ai_privacy_filter.route_exceptions import load as load_routes, save as save_routes
        route_snapshot=rules/"route-rules.json"
        save_routes(load_routes(),route_snapshot)
        env=os.environ.copy()
        env.pop("AI_FILTER_EXTERNAL_MCP_SNAPSHOT",None)
        env.pop("AI_FILTER_ROUTE_SNAPSHOT",None)
        env.pop("AI_FILTER_TEST_DIAGNOSTICS",None)
        env["AI_FILTER_BLOCK_LOG"]=str(BASE/"logs"/spec["log"])
        env["AI_FILTER_PROVIDER"]=policy
        env.pop("AI_FILTER_SESSION_ID",None)
        env.pop(PARENT_SCOPE_ENV,None)
        env.pop(CROSS_PROVIDER_ENV,None)
        proxy_env=env.copy()
        proxy_env["AI_FILTER_SESSION_ID"]=session_id
        proxy_env["AI_FILTER_EXTERNAL_MCP_SNAPSHOT"]=str(snapshot)
        proxy_env["AI_FILTER_ROUTE_SNAPSHOT"]=str(route_snapshot)
        for key in (*PROXY_KEYS,"NO_PROXY","no_proxy","SSL_CERT_FILE","SSL_CERT_DIR","NODE_EXTRA_CA_CERTS","CODEX_CA_CERTIFICATE"):
            proxy_env.pop(key,None)
        proxy=None
        child=None
        try:
            launch = proxy_command(port,state)
            # Keep the bound reservation until immediately before mitmproxy takes
            # over. Other supervisors cannot select this port while registered.
            # A non-cooperating listener still must pass the unique-CA TLS test.
            reservation.close()
            if stop_file.exists():
                return 130
            if listening(port):
                raise FilterError(f"Port {port} is occupied; refusing to use an unknown proxy.")
            proxy=subprocess.Popen(launch,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True,env=proxy_env)
            ca=state/"mitmproxy-ca-cert.pem"
            # First-time uv setup may be slow; do not run until the proxy is ready.
            for _ in range(480):
                if stop_file.exists(): return 130
                if proxy.poll() is not None: raise FilterError("Privacy proxy startup failed. Check uv/mitmproxy installation.")
                if ca.is_file() and listening(port): break
                time.sleep(.25)
            else: raise FilterError("Privacy proxy startup timed out.")
            proxy_test(port,ca,policy,state)
            if stop_file.exists():
                return 130
            if proxy.poll() is not None:
                raise FilterError("Proxy stopped during startup.")
            if check: return 0
            env.update(extra)
            env.update(proxy_environment(port,ca))
            # Publication happens only after successful isolation and unique-CA
            # proxy tests. Nested calls must match this immutable parent scope.
            env[PARENT_SCOPE_ENV]=publish_parent_scope(provider,policy,port,session_id,stop_file,ca)
            if policy==CROSS_PROVIDER_POLICY:
                env[CROSS_PROVIDER_ENV]="1"
                print("WARNING: Cross-provider scope explicitly enabled (ordinary Claude, Codex and Antigravity routes only).",file=sys.stderr)
            if policy=="claude-remote":
                print("WARNING: Remote Control syncs conversation data to Anthropic.",file=sys.stderr)
            with guard(port,command,state) as protected:
                if stop_file.exists() or proxy.poll() is not None:
                    raise FilterError("Proxy stopped before launch.")
                child=subprocess.Popen(protected,env=env)
                print(f"{provider} Privacy Filter ON (session {session_id}, proxy 127.0.0.1:{port}). Ctrl+C or stop command closes protected session.",file=sys.stderr)
                while child.poll() is None:
                    if stop_file.exists() or proxy.poll() is not None:
                        print("Stop requested or proxy failed; closing protected session.",file=sys.stderr)
                        stop_process(child)
                        return 130
                    time.sleep(.1)
                return child.returncode
        finally:
            stop_process(child)
            stop_process(proxy, group=True)

# A single private registry serializes publication of reservations and stop
# snapshots across providers. Each session owns its own lock and stop marker;
# no command discovers or signals processes by PID or name.
_TOKEN = re.compile(r"[0-9a-f]{32}")

def private_dir(path):
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise FilterError(f"Runtime directory is not private and owned by this user: {path}")
    return path

def lock_file(path, create=True):
    flags = (os.O_RDWR if create else os.O_RDONLY) | os.O_NOFOLLOW | (os.O_CREAT if create else 0)
    fd = os.open(path, flags, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise FilterError(f"Runtime lock is not a private regular file: {path}")
        return os.fdopen(fd, "r+" if create else "r")
    except BaseException:
        os.close(fd)
        raise

@contextmanager
def registry():
    root = private_dir(BASE/"runtime-sessions")
    with lock_file(root/"registry.lock") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield root

def locked_exclusive(lock):
    """Whether a separate file description currently holds an exclusive lock."""
    try:
        fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    fcntl.flock(lock,fcntl.LOCK_UN)
    return False

def records(root, stack):
    """Enumerate valid registered sessions with live handles.

    Called under registry lock. A crashed supervisor's record is not a live
    session, but retain its reserved port if something is still listening.
    Never guess an orphan's identity (or kill it by PID).
    """
    entries=[]
    for path in sorted(root.iterdir()):
        if not path.name.startswith("s-") or not _TOKEN.fullmatch(path.name[2:]):
            continue
        info=path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
            raise FilterError("Unexpected unsafe session registry entry; refusing to proceed.")
        token=path.name[2:]
        try:
            lock=stack.enter_context(lock_file(path/"lock", create=False))
        except FileNotFoundError:
            # A process interrupted before publishing metadata cannot have
            # started a proxy. Leave its uncommitted directory alone.
            continue
        active=locked_exclusive(lock)
        try:
            meta=json.loads((path/"session.json").read_text())
            provider,port,kind=meta["provider"],meta["port"],meta["kind"]
            if (meta["id"]!=token or provider not in PROVIDERS or type(port) is not int
                or not 1<=port<=65535 or kind not in ("check","run")):
                raise ValueError("invalid metadata")
        except (OSError,ValueError,KeyError,TypeError) as exc:
            if active:
                raise FilterError("Invalid metadata for a live session; refusing to proceed.") from exc
            continue
        entries.append(dict(provider=provider,id=token,port=port,kind=kind,
                            active=active,orphan=not active and listening(port),
                            lock=lock,stop=path/"stop",legacy=False))
    return entries

def legacy_records(providers, stack):
    """Old releases used an exclusive provider lock plus an active token.

    New releases take the same lock shared, so a legacy launch cannot race a
    new one for that provider. Do not treat shared locks as legacy sessions.
    """
    entries=[]
    for provider in providers:
        state=BASE/PROVIDERS[provider]["runtime"]
        if not state.exists():
            continue
        private_dir(state)
        try:
            lock=stack.enter_context(lock_file(state/"session.lock",create=False))
        except FileNotFoundError:
            continue
        if not locked_exclusive(lock):
            continue
        # Legacy registers its token just after acquiring the exclusive lock.
        for _ in range(15):
            try:
                token=(state/"active").read_text().strip()
            except FileNotFoundError:
                token=""
            if _TOKEN.fullmatch(token):
                entries.append(dict(provider=provider,id=token,port=None,kind="legacy",
                                    active=True,orphan=False,lock=lock,stop=state/("stop."+token),
                                    legacy=True,marker=state/"active"))
                break
            if not locked_exclusive(lock):
                break
            time.sleep(.1)
        else:
            raise FilterError(f"Legacy {provider} session is starting; retry shortly.")
    return entries

@contextmanager
def register(provider,check):
    # Compatibility lock prevents an old supervisor from running concurrently.
    legacy=private_dir(BASE/PROVIDERS[provider]["runtime"])
    with lock_file(legacy/"session.lock") as old_lock:
        try:
            fcntl.flock(old_lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
        except BlockingIOError:
            raise FilterError(f"A legacy protected {provider} session is running. Stop it before launching this version.")
        path=None
        reservation=None
        with ExitStack() as owner:
            try:
                with registry() as root, ExitStack() as readers:
                    occupied={r["port"] for r in records(root,readers) if r["active"] or r["orphan"]}
                    # The OS picks a free loopback TCP port; the registry keeps
                    # it reserved even during the brief proxy handoff.
                    for _ in range(128):
                        candidate=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
                        try:
                            candidate.bind(("127.0.0.1",0))
                            port=candidate.getsockname()[1]
                            if port not in occupied:
                                # macOS sandbox syntax permits the localhost
                                # hostname (both IP families), not an IPv4 literal.
                                # Occupy the matching IPv6 loopback TCP port for
                                # the session, without listening, so another
                                # service can't use the allowed alias.
                                if sys.platform=="darwin":
                                    v6=None
                                    try:
                                        v6=socket.socket(socket.AF_INET6,socket.SOCK_STREAM)
                                        v6.setsockopt(socket.IPPROTO_IPV6,socket.IPV6_V6ONLY,1)
                                        v6.bind(("::1",port))
                                    except OSError as exc:
                                        if v6 is not None: v6.close()
                                        if exc.errno==errno.EADDRINUSE:
                                            candidate.close()
                                            continue
                                        if exc.errno not in (errno.EAFNOSUPPORT,errno.EPROTONOSUPPORT,errno.EADDRNOTAVAIL):
                                            raise
                                    else:
                                        owner.callback(v6.close)
                                reservation=candidate
                                break
                        except OSError:
                            candidate.close()
                            raise
                        candidate.close()
                    if reservation is None:
                        raise FilterError("Could not reserve a private proxy port.")
                    owner.callback(reservation.close)
                    token=secrets.token_hex(16)
                    candidate_path=root/("s-"+token)
                    candidate_path.mkdir(mode=0o700)
                    path=candidate_path
                    lock=owner.enter_context(lock_file(path/"lock"))
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    # Publish while registry lock is held; no partially
                    # registered session can be observed by another supervisor.
                    with os.fdopen(os.open(path/"session.json",os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"w") as meta:
                        json.dump({"id":token,"provider":provider,"port":port,"kind":"check" if check else "run"},meta)
                yield token,port,path/"stop",reservation
            finally:
                if path is not None:
                    with registry():
                        # Open lock handles in concurrent stop commands remain
                        # valid until owner exits and releases the lock.
                        shutil.rmtree(path)

def private_read(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,"r") as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
            raise FilterError("Inherited scope metadata is not a private regular file.")
        return stream.read()

def require_private_dir(path):
    info=path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
        raise FilterError("Inherited scope directory is not private.")
    return path

def certificate_digest(ca):
    # mitmproxy may default to 0644 for the public CA certificate, but its
    # temporary directory is private. The CA key is never exposed to logs.
    fd=os.open(ca,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid():
            raise FilterError("Inherited CA is not the session's regular certificate.")
        return hashlib.sha256(stream.read()).hexdigest()

def publish_parent_scope(provider,policy,port,session_id,stop_file,ca):
    marker={"id":session_id,"provider":provider,"port":port,"nonce":secrets.token_hex(32)}
    metadata=dict(marker,policy=policy,ca=str(ca),ca_sha256=certificate_digest(ca),
                  host_netns=os.readlink("/proc/self/ns/net") if sys.platform=="linux" else None)
    path=stop_file.parent/"scope.json"
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"w") as stream:
        json.dump(metadata,stream)
    return json.dumps(marker,separators=(",",":"))

def parse_parent_marker(raw):
    try:
        marker=json.loads(raw)
        if (not isinstance(marker,dict) or set(marker)!={"id","provider","port","nonce"}
            or not isinstance(marker["id"],str) or not _TOKEN.fullmatch(marker["id"])
            or marker["provider"] not in PROVIDERS
            or type(marker["port"]) is not int or not 1<=marker["port"]<=65535
            or not isinstance(marker["nonce"],str) or not re.fullmatch(r"[0-9a-f]{64}",marker["nonce"])):
            raise ValueError("invalid inherited marker")
        return marker
    except (ValueError,TypeError,KeyError) as exc:
        raise FilterError("Invalid inherited privacy scope; refusing to launch.") from exc

def parent_running(lock,stop_file,port):
    return (not stop_file.exists() and locked_exclusive(lock) and listening(port))

@contextmanager
def inherited_scope(provider):
    marker=parse_parent_marker(os.environ[PARENT_SCOPE_ENV])
    root=require_private_dir(BASE/"runtime-sessions")
    path=require_private_dir(root/("s-"+marker["id"]))
    with lock_file(path/"lock",create=False) as lock:
        try:
            session=json.loads(private_read(path/"session.json"))
            scope=json.loads(private_read(path/"scope.json"))
            if (any(session.get(k)!=marker[k] for k in ("id","provider","port"))
                or session.get("kind")!="run"
                or any(scope.get(k)!=value for k,value in marker.items())
                or scope.get("policy") not in (PROVIDERS[marker["provider"]]["policy"],CROSS_PROVIDER_POLICY)):
                raise FilterError("Inherited scope does not match a live local-mode parent session.")
            if marker["provider"]!=provider and scope["policy"]!=CROSS_PROVIDER_POLICY:
                raise FilterError("A protected parent cannot launch a different provider inside its network scope without explicit cross-provider opt-in.")
            ca=Path(scope["ca"])
            if not ca.is_absolute() or ca.name!="mitmproxy-ca-cert.pem":
                raise FilterError("Invalid inherited CA path.")
            require_private_dir(ca.parent)
            if certificate_digest(ca)!=scope["ca_sha256"]:
                raise FilterError("Inherited CA does not match the verified parent certificate.")
            expected=proxy_environment(marker["port"],ca)
            if any(os.environ.get(key)!=value for key,value in expected.items()):
                raise FilterError("Inherited proxy/CA environment differs from the verified parent scope.")
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
            raise FilterError("Cannot verify inherited privacy scope metadata.") from exc
        stop_file=path/"stop"
        if not parent_running(lock,stop_file,marker["port"]):
            raise FilterError("Parent proxy or supervisor is no longer active.")
        if sys.platform=="darwin":
            # The canary must fail without applying a fresh sandbox. A forged
            # marker in an unconfined terminal fails this independent test.
            verify_macos_network(marker["port"])
        elif sys.platform=="linux":
            from ai_privacy_filter.linux_guard import _verify_network
            actual=os.readlink("/proc/self/ns/net")
            expected_ns=private_read(ca.parent/"guard-runtime"/"linux-network-namespace").strip()
            host_ns=scope["host_netns"]
            if (not isinstance(host_ns,str) or actual!=expected_ns or actual==host_ns):
                raise FilterError("Inherited process is not in its parent's isolated network namespace.")
            _verify_network(host_ns,marker["port"])
        else:
            supported()
        # Directly test this inherited scope; never start another proxy or
        # nest an OS sandbox, and never trust an environment marker alone.
        verify_proxy_command(proxy_test_command(marker["port"],ca,scope["policy"]))
        if not parent_running(lock,stop_file,marker["port"]):
            raise FilterError("Parent proxy stopped during inherited-scope verification.")
        yield marker,lock,stop_file,expected,scope["policy"]

def cross_requested(args):
    args=list(args)
    wanted=args[:1]==[CROSS_PROVIDER_ARG] or os.environ.get(CROSS_PROVIDER_ENV)=="1"
    if args[:1]==[CROSS_PROVIDER_ARG]:
        args=args[1:]
    if CROSS_PROVIDER_ARG in args:
        raise FilterError("Cross-provider opt-in must be the first launcher argument.")
    if wanted and "--privacy-remote" in args:
        raise FilterError("Cross-provider scope cannot be combined with Remote Control.")
    return args,wanted

def run_nested(provider,args,check):
    args,cross=cross_requested(args)
    if "--privacy-remote" in args:
        raise FilterError("Remote Control cannot be started from a protected parent scope.")
    with inherited_scope(provider) as (marker,lock,stop_file,expected,parent_policy):
        if cross and parent_policy!=CROSS_PROVIDER_POLICY:
            raise FilterError("A nested launcher cannot widen its parent's existing provider scope.")
        # If the verified parent opted in, every ordinary provider's
        # command_for restrictions still apply, and only its union proxy is used.
        if check:
            print("Inherited privacy scope and proxy self-test passed.",file=sys.stderr)
            return 0
        command,extra,policy=command_for(provider,args)
        if policy!=PROVIDERS[provider]["policy"]:
            raise FilterError("Nested command would change the parent's provider scope.")
        env=os.environ.copy()
        env.update(extra)
        env.update(expected)
        if parent_policy==CROSS_PROVIDER_POLICY:
            env[CROSS_PROVIDER_ENV]="1"
        else:
            env.pop(CROSS_PROVIDER_ENV,None)
        if not parent_running(lock,stop_file,marker["port"]):
            raise FilterError("Parent proxy stopped before nested launch.")
        print(f"{provider} reusing verified protected parent scope {marker['id']}.",file=sys.stderr)
        child=None
        try:
            child=subprocess.Popen(command,env=env)
            while child.poll() is None:
                # Parent supervisor independently watches its proxy. When
                # either shuts down, the inherited OS scope still blocks
                # direct network, and this child is terminated.
                if not parent_running(lock,stop_file,marker["port"]):
                    print("Protected parent stopped; closing nested child.",file=sys.stderr)
                    stop_process(child)
                    return 130
                time.sleep(.15)
            return child.returncode
        finally:
            stop_process(child)

def run(provider,args,check=False):
    supported()
    if PARENT_SCOPE_ENV in os.environ:
        return run_nested(provider,list(args),check)
    args,cross=cross_requested(args)
    with register(provider,check) as (token,port,stop_file,reservation):
        print(f"{provider} protected session {token} (proxy 127.0.0.1:{port})",file=sys.stderr)
        return run_session(provider,args,stop_file,check,port=port,session_id=token,reservation=reservation,cross=cross)

def status(provider="all"):
    providers=tuple(PROVIDERS) if provider=="all" else (provider,)
    with registry() as root, ExitStack() as stack:
        entries=[r for r in records(root,stack) if r["provider"] in providers and (r["active"] or r["orphan"])]
        entries.extend(legacy_records(providers,stack))
        if not entries:
            print("No protected sessions running.")
        for entry in entries:
            address=f"127.0.0.1:{entry['port']}" if entry["port"] else "legacy port"
            state="orphaned listener (inspect manually)" if entry["orphan"] else (
                "stopping" if entry["stop"].exists() else "active")
            print(f"{entry['provider']:12} {entry['id']}  {address:<21} {entry['kind']:<7} {state}")
    return 0

def stop(provider="all",session_id=None):
    if session_id is not None and (provider=="all" or not _TOKEN.fullmatch(session_id)):
        raise FilterError("Targeted stop requires a provider and the full 32-character session ID from status.")
    providers=tuple(PROVIDERS) if provider=="all" else (provider,)
    with ExitStack() as stack:
        with registry() as root:
            entries=[r for r in records(root,stack) if r["provider"] in providers and (r["active"] or r["orphan"])]
            entries.extend(legacy_records(providers,stack))
            if session_id is not None:
                entries=[r for r in entries if r["id"]==session_id]
                if not entries:
                    print("No matching protected session.",file=sys.stderr)
                    return 1
            if not entries:
                print(f"No protected {provider} session running.")
                return 0
            orphans=[r for r in entries if r["orphan"]]
            pending=[r for r in entries if r["active"]]
            # Signal every session in the initial snapshot before waiting on
            # any. New sessions can register after the registry lock is released.
            for entry in pending:
                entry["stop"].touch(mode=0o600)
        for entry in orphans:
            print(f"{entry['provider']} {entry['id']}: no live supervisor; listener not stopped. Inspect manually.",file=sys.stderr)
        deadline=time.monotonic()+45
        while pending and time.monotonic()<deadline:
            remaining=[]
            for entry in pending:
                if entry["legacy"]:
                    # A later legacy/new session using the old provider lock
                    # must not be mistaken for the now-stopped original token.
                    try:
                        if entry["marker"].read_text().strip()!=entry["id"]:
                            print(f"Protected {entry['provider']} session {entry['id']} stopped.")
                            continue
                    except FileNotFoundError:
                        print(f"Protected {entry['provider']} session {entry['id']} stopped.")
                        continue
                if locked_exclusive(entry["lock"]):
                    remaining.append(entry)
                else:
                    print(f"Protected {entry['provider']} session {entry['id']} stopped.")
            pending=remaining
            if pending:
                time.sleep(.1)
        for entry in pending:
            print(f"{entry['provider']} {entry['id']}: stop requested, shutdown not yet verified.",file=sys.stderr)
        return 2 if pending or orphans else 0

def logs(provider,args):
    p=argparse.ArgumentParser()
    p.add_argument("-n","--lines",type=int,default=50)
    p.add_argument("--summary",action="store_true")
    p.add_argument("--follow",action="store_true")
    opts=p.parse_args(args)
    log=BASE/"logs"/PROVIDERS[provider]["log"]
    if not log.exists():
        print("No blocked-request log yet."); return 0
    if opts.follow:
        tail=shutil.which("tail")
        if not tail: raise FilterError("tail required for --follow")
        return subprocess.call([tail,"-n",str(max(0,opts.lines)),"-F",str(log)])
    def records():
        # Snapshot finite reads under the same lock as writer/rotation. Legacy
        # records without a session field are still supported.
        with lock_file(log.with_name(log.name+".lock")) as lock:
            fcntl.flock(lock,fcntl.LOCK_SH)
            for file in [log.with_name(log.name+"."+str(i)) for i in (3,2,1)]+[log]:
                if not file.exists(): continue
                with file.open() as f:
                    for line in f:
                        try: yield json.loads(line)
                        except json.JSONDecodeError: pass
    if opts.summary:
        for (host,reason),n in Counter((r["host"],r["reason"]) for r in records()).most_common():
            print(f"{n:6}  {reason:<16} {host}")
    else:
        for r in deque(records(),maxlen=max(0,opts.lines)):
            session=r.get("session","-")
            print(f"{r['time']}  {session:<12} {r['method']:<9} {r['host']}{r['path']}  [{r['reason']}]")
    return 0

def main(argv=None):
    os.umask(0o077)
    args=list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h","--help"):
        print("Usage: ai-privacy-filter run PROVIDER [--privacy-cross-provider] [CLI args...] | check PROVIDER | status [PROVIDER|all] | stop [PROVIDER|all] [SESSION_ID] | logs PROVIDER [--summary|--follow] | native PROVIDER [CLI args...] | mcp {list,add,remove,test} | route {list,add,remove,test}")
        print("Providers: "+", ".join(PROVIDERS)); return 0 if args else 2
    action=args.pop(0)
    try:
        if PACKAGE.parent.name!="src" or not (PACKAGE.parents[1]/"pyproject.toml").is_file():
            raise FilterError("Run the launcher from the source checkout using scripts/filter_cli.py or install.sh, not a detached wheel.")
        if action=="native":
            if os.environ.get(PARENT_SCOPE_ENV):
                raise FilterError("Native launch is not allowed from an existing protected parent scope.")
            provider=args.pop(0) if args else ""
            from ai_privacy_filter.path_shims import resolve_executable
            executable=resolve_executable(provider,BASE)
            print(f"{provider}0: native CLI (AI Privacy Filter not applied).",file=sys.stderr,flush=True)
            return subprocess.call([executable,*args])
        if action=="mcp":
            from ai_privacy_filter.external_mcp import cli
            return cli(args)
        if action=="route":
            from ai_privacy_filter.route_exceptions import cli
            return cli(args)
        if sys.platform == "darwin" and action in ("run","check","status","stop","logs"):
            adapter=PACKAGE.parents[1]/"macos_vm/admin.py"
            active=adapter.parent/"build/persistent/endpoint.json"
            # Status/stop of a dormant VM still support the previous local
            # registry for migration and cleanup. Never launch a native CLI.
            if action in ("run","check","logs") or active.exists():
                if not adapter.is_file():
                    raise FilterError("macOS VM backend missing; reinstall the source distribution. No native fallback.")
                return subprocess.call([sys.executable,"-I","-B",str(adapter),action,*args])
        provider=args.pop(0) if args else ("all" if action in ("stop","status") else "")
        supported()
        if action=="stop" and provider=="all" and not args:
            return stop("all")
        if action=="status" and provider=="all" and not args:
            return status("all")
        if provider not in PROVIDERS:
            raise FilterError("Provider must be claude, codex, or antigravity.")
        if action=="run": return run(provider,args)
        if action=="check" and not args: return run(provider,[],check=True)
        if action=="stop" and len(args)<=1: return stop(provider,args[0] if args else None)
        if action=="status" and not args: return status(provider)
        if action=="logs": return logs(provider,args)
        raise FilterError("Invalid command. Use --help.")
    except (FilterError,OSError,subprocess.SubprocessError,RuntimeError) as exc:
        print(f"Privacy filter: {exc}",file=sys.stderr); return 1
    except KeyboardInterrupt:
        return 130

if __name__=="__main__":
    signal.signal(signal.SIGTERM,lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    raise SystemExit(main())
