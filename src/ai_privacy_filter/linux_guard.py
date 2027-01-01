"""Unprivileged Linux/WSL2 network isolation for local AI CLI sessions.

The proxy stays in the host network namespace. The client runs in a new
network namespace with only loopback. A private Unix socket carries bytes
from the client's loopback listener to the *one* host proxy address.

This is network confinement, not a security sandbox against malicious
same-user code. Host files (including other pathname Unix sockets under
unmasked directories) are still accessible. Do not expose privileged
host-side IPC services to an untrusted agent.
"""
from __future__ import annotations

import configparser
import contextlib
import errno
import json
import tempfile
import os
from pathlib import Path
import shutil
import socket
import socketserver
import subprocess
import sys
import threading


class GuardError(RuntimeError):
    pass


def _pump(source: socket.socket, target: socket.socket) -> None:
    try:
        while True:
            data = source.recv(65536)
            if not data:
                break
            target.sendall(data)
    except OSError:
        pass
    finally:
        with contextlib.suppress(OSError):
            target.shutdown(socket.SHUT_WR)


def _bridge(a: socket.socket, b: socket.socket) -> None:
    t = threading.Thread(target=_pump, args=(a, b), daemon=True)
    t.start()
    _pump(b, a)
    t.join()


class _RelayHandler(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            with self.server.tracked(self.request), self.server.connect_target() as target:
                with self.server.tracked(target):
                    _bridge(self.request, target)
        except OSError:
            # A failed proxy connection never falls back to external network.
            return


class _RelayLifecycle:
    def __init__(self, *args, **kwargs):
        self._active_lock = threading.Lock()
        self._active = set()
        self._closing = False
        super().__init__(*args, **kwargs)

    @contextlib.contextmanager
    def tracked(self, stream):
        with self._active_lock:
            if self._closing:
                raise OSError("Relay is stopping")
            self._active.add(stream)
        try:
            yield
        finally:
            with self._active_lock:
                self._active.discard(stream)

    def server_close(self):
        with self._active_lock:
            self._closing = True
            for stream in self._active:
                with contextlib.suppress(OSError):
                    stream.shutdown(socket.SHUT_RDWR)
        super().server_close()


class _UnixRelay(_RelayLifecycle, socketserver.ThreadingUnixStreamServer):
    daemon_threads = True

    def __init__(self, path: str, port: int):
        self.port = port
        super().__init__(path, _RelayHandler)

    def connect_target(self):
        target = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        target.settimeout(None)
        return target


class _LoopbackRelay(_RelayLifecycle, socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, port: int, unix_path: str):
        self.unix_path = unix_path
        super().__init__(("127.0.0.1", port), _RelayHandler)

    def connect_target(self):
        target = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            target.connect(self.unix_path)
            return target
        except BaseException:
            target.close()
            raise


@contextlib.contextmanager
def _serving(server):
    t = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1},
                         daemon=True)
    t.start()
    try:
        yield
    finally:
        server.shutdown()
        server.server_close()
        t.join(timeout=2)


def _is_beneath(path: Path, directory: Path) -> bool:
    try:
        path.relative_to(directory)
        return True
    except ValueError:
        return False



def _is_wsl() -> bool:
    kernel = os.uname().release.lower()
    return "wsl" in kernel or "microsoft-standard" in kernel or bool(os.environ.get("WSL_DISTRO_NAME"))


def _validate_wsl() -> None:
    if not _is_wsl():
        return
    # WSL1 cannot support the requested Linux network namespace. WSL2
    # interop must be shut off to avoid launching native Windows programs
    # outside the Linux namespace or inheriting their unfiltered access.
    kernel = os.uname().release.lower()
    if "microsoft-standard" not in kernel and "wsl2" not in kernel:
        raise GuardError("WSL2 is required; WSL1 is unsupported.")
    config = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=("#", ";"))
    message = ("Disable Windows interop in /etc/wsl.conf: [interop], "
               "enabled=false, appendWindowsPath=false; then run wsl --shutdown "
               "from Windows and restart the distribution.")
    try:
        with Path("/etc/wsl.conf").open(encoding="utf-8") as file:
            config.read_file(file)
        if config.getboolean("interop", "enabled", fallback=True):
            raise GuardError(message)
        if config.getboolean("interop", "appendWindowsPath", fallback=True):
            raise GuardError(message)
        interop_socket = os.environ.get("WSL_INTEROP")
        if interop_socket and Path(interop_socket).is_socket():
            raise GuardError(message)
        for entry in Path("/proc/sys/fs/binfmt_misc").glob("WSLInterop*"):
            if entry.read_text().splitlines()[0].strip().lower() != "disabled":
                raise GuardError(message)
    except (OSError, ValueError, IndexError, configparser.Error) as exc:
        raise GuardError(message) from exc


def _namespace_command(bwrap: str, state: Path, helper: Path,
                       socket_path: Path, port: int, command: list[str], protected=()) -> list[str]:
    cwd = Path.cwd().resolve()
    # A clean /run and /tmp hides common host IPC (systemd/D-Bus/Docker/WSL
    # interop sockets), without changing the host. Preserve the private
    # guard state and the specifically selected working directory if needed.
    args = [bwrap, "--unshare-user", "--disable-userns", "--unshare-net",
            "--unshare-pid", "--unshare-ipc", "--die-with-parent",
            "--cap-drop", "ALL", "--bind", "/", "/", "--dev-bind", "/dev", "/dev",
            "--proc", "/proc", "--tmpfs", "/run", "--tmpfs", "/tmp"]
    masked = [Path("/run"), Path("/tmp")]
    if _is_wsl() and Path("/init").is_file():
        args.extend(["--ro-bind", "/dev/null", "/init"])
    if Path("/mnt/wslg").is_dir():
        args.extend(["--tmpfs", "/mnt/wslg"])
        masked.append(Path("/mnt/wslg"))
    for path in (state, cwd):
        for directory in masked:
            if path == directory:
                raise GuardError(f"Cannot use entire masked directory {directory} as state or cwd.")
            if _is_beneath(path, directory):
                args.extend(["--bind", str(path), str(path)])
                break

    runtime = state / "xdg-runtime"
    runtime.mkdir(mode=0o700, exist_ok=True)
    marker_dir=state/"guard-runtime"
    marker_dir.mkdir(mode=0o700,exist_ok=True)
    # Last mounts override the writable root/cwd binds. Keep only the two
    # private runtime directories writable within otherwise read-only state.
    for path in (*protected,state):
        path=Path(path).resolve()
        args.extend(["--ro-bind",str(path),str(path)])
    for path in (runtime,marker_dir):
        args.extend(["--bind",str(path),str(path)])
    for name in ("SSH_AUTH_SOCK", "DBUS_SESSION_BUS_ADDRESS", "WSL_INTEROP",
                 "DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY"):
        args.extend(["--unsetenv", name])
    args.extend(["--setenv", "XDG_RUNTIME_DIR", str(runtime),
                 "--chdir", str(cwd), "--", sys.executable, str(helper), "--inside",
                 str(socket_path), str(port), os.readlink("/proc/self/ns/net"),
                 *command])
    return args


@contextlib.contextmanager
def guard(port: int, command: list[str], state: Path, *, protected=()):
    """Yield guarded command; keep this context open until the child exits.

    Requires Linux with an installed bubblewrap that supports user namespaces
    and --disable-userns. Failure to isolate must fail closed. The inner
    preflight runs inside the *actual* namespace before the CLI can start.
    """
    if sys.platform != "linux":
        raise GuardError("Linux network guard requires Linux or WSL2.")
    if not 1 <= port <= 65535 or not command:
        raise GuardError("Invalid proxy port or child command.")
    _validate_wsl()
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise GuardError("Install bubblewrap (bwrap) on Linux/WSL2 before running.")
    state = Path(state).resolve()
    if not state.is_dir() or state.stat().st_uid != os.getuid() or state.stat().st_mode & 0o077:
        raise GuardError("Proxy state directory must be private and owned by the current user.")
    socket_path = state / "linux-proxy.sock"
    if len(os.fsencode(socket_path)) > 100:
        raise GuardError("Temporary state path too long for a Unix socket; use a shorter TMPDIR.")
    helper = state / "linux-guard-inner.py"
    shutil.copyfile(Path(__file__).resolve(), helper)
    helper.chmod(0o600)
    # Private directory and socket restrict access to the current user.
    server = _UnixRelay(str(socket_path), port)
    try:
        socket_path.chmod(0o600)
        canaries=[]
        probe_dirs=[]
        try:
            for path in (*protected,state):
                directory=Path(tempfile.mkdtemp(dir=path,prefix='.aipf-probe-dir-'));probe_dirs.append(directory)
                with tempfile.NamedTemporaryFile(dir=directory,prefix='.aipf-probe-',delete=False) as f:
                    f.write(b'unchanged');canaries.append(Path(f.name))
            guarded_command = _namespace_command(bwrap, state, helper, socket_path, port, command, protected)
            # Pass test paths to inner guard, not the protected application.
            i=guarded_command.index("--")
            guarded_command[i:i]=["--setenv","AI_FILTER_RO_CANARIES",json.dumps([str(p) for p in canaries])]
            with _serving(server):
                yield guarded_command
        finally:
            for d in probe_dirs:
                shutil.rmtree(d,ignore_errors=True);shutil.rmtree(d.with_name(d.name+'-renamed'),ignore_errors=True)
    finally:
        server.server_close()
        socket_path.unlink(missing_ok=True)


def _verify_network(host_namespace: str, port: int) -> None:
    if os.readlink("/proc/self/ns/net") == host_namespace:
        raise GuardError("Network namespace was not isolated.")
    names = {name for _, name in socket.if_nameindex()}
    if names != {"lo"}:
        raise GuardError("Unexpected non-loopback network interface in sandbox.")
    # TEST-NET documentation addresses; no user data, DNS, or UDP payload
    # are sent. A working direct route is a fatal misconfiguration.
    for family, address in ((socket.AF_INET, ("192.0.2.1", 443)),
                            (socket.AF_INET6, ("2001:db8::1", 443, 0, 0))):
        for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
            try:
                probe = socket.socket(family, kind)
            except OSError as exc:
                if exc.errno in (errno.EAFNOSUPPORT, errno.EPROTONOSUPPORT):
                    continue
                raise
            with probe:
                probe.settimeout(1)
                try:
                    probe.connect(address)
                except OSError as exc:
                    if exc.errno not in (errno.ENETUNREACH, errno.EHOSTUNREACH,
                                         errno.EACCES, errno.EPERM, errno.EADDRNOTAVAIL):
                        raise GuardError("Could not establish that the direct route is blocked.") from exc
                else:
                    raise GuardError("Direct outbound TCP/UDP route is available.")

    # Verify that the sole relay reaches the actual allowlist proxy and
    # rejects an intentionally unknown destination (reserved .invalid).
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=3) as s:
            s.sendall(b"CONNECT privacy-filter.invalid:443 HTTP/1.1\r\n"
                      b"Host: privacy-filter.invalid:443\r\n\r\n")
            with s.makefile("rb") as response:
                line = response.readline(4096).split()
                if len(line) < 2 or line[1] != b"403":
                    raise GuardError("Proxy test did not return the required blocked status.")
    except OSError as exc:
        raise GuardError("Could not reach the isolated allowlist proxy.") from exc


def _inside(socket_path: str, port: int, namespace: str, command: list[str]) -> int:
    try:
        with _serving(_LoopbackRelay(port, socket_path)):
            _verify_network(namespace, port)
            canaries=json.loads(os.environ.pop("AI_FILTER_RO_CANARIES","[]"))
            with tempfile.NamedTemporaryFile(dir=Path(socket_path).parent/'guard-runtime',delete=False) as f:
                f.write(b'replacement'); replacement=Path(f.name)
            try:
                for raw in canaries:
                    p=Path(raw)
                    alias=replacement.with_name(p.name+'-alias')
                    for operation in (lambda: p.write_text('bad'),lambda: os.replace(replacement,p),lambda: p.unlink(),lambda: p.with_name(p.name+'-new').write_text('bad'),
                        lambda: os.symlink(replacement,p.with_name(p.name+'-symlink')),lambda: os.link(replacement,p.with_name(p.name+'-hardlink')),
                        lambda: os.rename(p.parent,p.parent.with_name(p.parent.name+'-renamed')),lambda: os.link(p,alias)):
                        try: operation()
                        except OSError: pass
                        else: raise GuardError('Filesystem confinement self-test failed.')
                    if p.read_bytes()!=b'unchanged': raise GuardError('Filesystem confinement canary altered.')
            finally:
                replacement.unlink(missing_ok=True)
                for raw in canaries: replacement.with_name(Path(raw).name+'-alias').unlink(missing_ok=True)
            # New child invocations can prove they inherited this exact
            # network namespace, rather than merely possessing parent env vars.
            state=Path(socket_path).parent
            marker_dir=state/"guard-runtime"
            marker=marker_dir/"linux-network-namespace"
            temporary=marker_dir/("linux-network-namespace."+str(os.getpid()))
            try:
                with os.fdopen(os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"w") as stream:
                    stream.write(os.readlink("/proc/self/ns/net"))
                os.replace(temporary,marker)
            finally:
                temporary.unlink(missing_ok=True)
            print("Linux isolation verified: direct TCP/UDP blocked; allowlist proxy reachable.",
                  file=sys.stderr)
            # Shared terminal and ordinary stdio for interactive sessions.
            # The PID namespace and --die-with-parent reap children on exit.
            child = subprocess.Popen(command)
            try:
                return child.wait()
            except KeyboardInterrupt:
                try:
                    return child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.terminate()
                    return child.wait(timeout=3)
    except (OSError, GuardError, subprocess.SubprocessError) as exc:
        print(f"Linux privacy guard failed; protected CLI not available: {exc}",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    if len(sys.argv) < 6 or sys.argv[1] != "--inside":
        raise SystemExit("Internal privacy guard helper; use the normal launcher.")
    raise SystemExit(_inside(sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5:]))
