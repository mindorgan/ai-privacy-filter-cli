#!/usr/bin/env python3
"""Opt-in PATH frontends; never replace or silently launch the original CLI."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import shlex
import stat
import sys

try:
    import fcntl
except ImportError:
    fcntl = None

COMMANDS = {"claude": "claude", "codex": "codex", "antigravity": "agy"}
MARKER = b"# AI Privacy Filter PATH shim v1\n"
SHIM_ENV = "AI_PRIVACY_FILTER_SHIM_DIR"
WRAPPER_NAMES = {"filter_cli.py", "path_shims.py"}
for _provider in COMMANDS:
    WRAPPER_NAMES.update({f"{_provider}-filtered.py", f"start-{_provider}.sh"})


def shim_root() -> Path:
    return Path.home().resolve() / ".local/share/ai-privacy-filter/shims"


def _is_shim_directory(path: str) -> bool:
    try:
        p = Path(path).resolve()
        return (
            p.parent == shim_root().resolve()
            and re.fullmatch(r"[0-9a-f]{24}", p.name) is not None
        )
    except (OSError, RuntimeError, ValueError):
        return False


def _our_wrapper(path: Path, base: Path) -> bool:
    """Recognize our generated shims, direct wrappers, and aliases to them."""
    try:
        real = path.resolve(strict=True)
        if (real.name in {"vm-cli.py","native-cli.py"} or
                any(x in {"macos_vm","LinuxVMLab"} for x in real.parts) or
                ("shims" in real.parts and any(x.startswith("ai-privacy-filter") for x in real.parts))):
            return True
        if _is_shim_directory(str(path.parent)) or _is_shim_directory(str(real.parent)):
            return True
        if real.parent in (base.resolve(),base.resolve()/"scripts") and real.name in WRAPPER_NAMES:
            return True
        # A copied shim or symlink to an older installation must not recurse.
        with real.open("rb") as stream:
            header = stream.read(4096)
        return (MARKER in header or b"from filter_cli import main" in header or b"from ai_privacy_filter.filter_cli import main" in header
                or b'filter_cli.py" run ' in header)
    except (OSError, RuntimeError, ValueError):
        # Do not try an executable whose identity could not be established.
        return True


def resolve_executable(provider: str, base: Path) -> str:
    """Find an executable outside any AI Privacy Filter frontend.

    This searches PATH in order, continuing past our wrappers instead of
    resolving the first wrapper back into the supervisor. The installed original CLI takes priority; the previously verified
    macOS Antigravity vendor executable is only a fallback.
    """
    if provider not in COMMANDS:
        raise RuntimeError(f"Unknown CLI provider: {provider}")
    name = COMMANDS[provider]
    base = Path(base)
    # Unlike shutil.which(), search ALL entries so our shim is not selected.
    candidates = [Path(entry or ".") / name for entry in os.get_exec_path()]
    candidates.append(Path.home() / ".local/bin" / name)
    if provider == "antigravity" and sys.platform == "darwin":
        candidates.append(base / "vendor" / "agy")
    for candidate in candidates:
        try:
            if (candidate.is_file() and os.access(candidate, os.X_OK)
                    and not _our_wrapper(candidate, base)):
                return str(candidate.resolve(strict=True))
        except (OSError, RuntimeError):
            continue
    raise RuntimeError(f"Install and sign in to official {name} CLI first (outside filter); executable not found.")


def _private_directory(path: Path) -> None:
    try:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = path.lstat()
    except OSError as exc:
        raise RuntimeError(f"Cannot prepare shim directory: {path}") from exc
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077):
        raise RuntimeError(f"Refusing non-private, symlinked, or foreign shim directory: {path}")


def prepare(base: Path) -> Path:
    """Create private shims for this exact project; conflicting files are untouched."""
    if fcntl is None or sys.platform not in ("darwin", "linux"):
        raise RuntimeError("PATH shims require macOS or Linux (including WSL).")
    base = Path(base).resolve(strict=True)
    launcher = base / "scripts" / "filter_cli.py"
    if not launcher.is_file():
        raise RuntimeError(f"Filter launcher not found: {launcher}")
    root = shim_root()
    _private_directory(root.parent)
    _private_directory(root)
    # The interpreter is part of the generated executable. Shells using
    # system Python and Conda Python must not conflict on the same shim path.
    identity = b"layout-v1.8\0" + os.fsencode(str(base)) + b"\0" + os.fsencode(sys.executable)
    identifier = hashlib.sha256(identity).hexdigest()[:24]
    target = root / identifier
    if any(c in str(target) for c in (":", "\n", "\r")):
        raise RuntimeError("Shim directory cannot contain a PATH separator or newline.")
    _private_directory(target)
    # Use a private lock, so two shells opting in concurrently cannot create
    # or validate different partial shim sets. Never follow symlinks.
    lock = target / ".prepare.lock"
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(lock, flags, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise RuntimeError(f"Unsafe shim lock: {lock}")
        fcntl.flock(fd, fcntl.LOCK_EX)
        contents = {}
        for provider, command in COMMANDS.items():
            # A shell frontend preserves arbitrary argument boundaries and cwd.
            payload = ("#!/bin/sh\n" + MARKER.decode()
                       + f"exec {shlex.quote(sys.executable)} {shlex.quote(str(launcher))} "
                       + f"run {provider} \"$@\"\n").encode()
            path = target / command
            contents[path] = payload
            if path.exists() or path.is_symlink():
                st = path.lstat()
                if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid()
                        or stat.S_IMODE(st.st_mode) != 0o700 or path.read_bytes() != payload):
                    raise RuntimeError(f"Conflicting shim file; left untouched: {path}")
        # A deliberately distinct command is available only when PATH
        # frontends are enabled. Preserve the ordinary protected commands.
        for provider, name in COMMANDS.items():
            for alias in ((name+"0","antigravity0") if provider=="antigravity" else (name+"0",)):
                path=target/alias
                payload=("#!/bin/sh\n"+MARKER.decode()
                         +f"exec {shlex.quote(sys.executable)} {shlex.quote(str(launcher))} "
                         +f"native {provider} \"$@\"\n").encode()
                contents[path]=payload
                if path.exists() or path.is_symlink():
                    st=path.lstat()
                    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)!=0o700 or path.read_bytes()!=payload:
                        raise RuntimeError(f"Conflicting shim file; left untouched: {path}")
        for path, payload in contents.items():
            if path.exists():
                continue
            wfd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o700)
            with os.fdopen(wfd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        return target
    finally:
        os.close(fd)


def updated_path(mode: str, target: str = "") -> str:
    """Remove only generated shim directories; preserve other PATH entries."""
    entries = os.environ.get("PATH", "").split(os.pathsep)
    rest = [p for p in entries if not (p and _is_shim_directory(p))]
    if mode == "prepend":
        if not target or not _is_shim_directory(target):
            raise RuntimeError("Not a generated shim directory.")
        rest.insert(0, target)
    elif mode != "remove":
        raise RuntimeError(f"Unknown PATH action: {mode}")
    return os.pathsep.join(rest)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "prepend", "remove", "original"))
    parser.add_argument("value", nargs="?")
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            if not args.value:
                raise RuntimeError("Project directory is required.")
            result = prepare(Path(args.value))
        elif args.action == "original":
            if not args.value:
                raise RuntimeError("Provider is required.")
            result = resolve_executable(args.value, Path(__file__).resolve().parents[2])
        else:
            result = updated_path(args.action, args.value or "")
        print(result)
        return 0
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"AI Privacy Filter: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
