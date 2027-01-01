"""Tests for the Linux guard. The namespace integration test runs on Linux."""
import contextlib
import errno
import os
from pathlib import Path
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from ai_privacy_filter import linux_guard as guard


class _Block(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.recv(4096)
        self.request.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")


class _FakeProxy(socketserver.ThreadingTCPServer):
    daemon_threads = True


class LinuxGuardTests(unittest.TestCase):
    @unittest.skipUnless(hasattr(socket, "AF_UNIX"), "requires Unix sockets")
    def test_round_trip_via_private_unix_relay(self):
        # Short /tmp basename on macOS and Linux avoids sockaddr path limits.
        with tempfile.TemporaryDirectory(dir="/tmp") as temp:
            socket_path = str(Path(temp) / "s")
            proxy = _FakeProxy(("127.0.0.1", 0), _Block)
            with guard._serving(proxy):
                unix = guard._UnixRelay(socket_path, proxy.server_address[1])
                with guard._serving(unix):
                    loop = guard._LoopbackRelay(0, socket_path)
                    with guard._serving(loop), socket.create_connection(loop.server_address, timeout=3) as client:
                        client.sendall(b"CONNECT privacy-filter.invalid:443 HTTP/1.1\r\n\r\n")
                        self.assertTrue(client.recv(4096).startswith(b"HTTP/1.1 403"))

    def test_guard_rejects_wrong_os(self):
        with mock.patch.object(guard.sys, "platform", "darwin"):
            with self.assertRaises(guard.GuardError):
                with guard.guard(12345, ["echo"], Path("/tmp")):
                    self.fail("should not yield")

    def test_missing_bwrap_fails_closed(self):
        with mock.patch.object(guard.sys, "platform", "linux"), \
             mock.patch.object(guard, "_validate_wsl"), \
             mock.patch.object(guard.shutil, "which", return_value=None):
            with self.assertRaises(guard.GuardError):
                with guard.guard(12345, ["echo"], Path("/tmp")):
                    self.fail("should not yield")

    def test_refuses_same_namespace(self):
        with mock.patch.object(guard.os, "readlink", return_value="host"):
            with self.assertRaisesRegex(guard.GuardError, "not isolated"):
                guard._verify_network("host", 12345)

    def test_refuses_non_loopback_network(self):
        with mock.patch.object(guard.os, "readlink", return_value="different"), \
             mock.patch.object(guard.socket, "if_nameindex", return_value=[(1, "lo"), (2, "eth0")]):
            with self.assertRaisesRegex(guard.GuardError, "non-loopback"):
                guard._verify_network("host", 12345)

    def test_refuses_working_direct_route(self):
        probe = mock.MagicMock()
        probe.__enter__.return_value = probe
        with mock.patch.object(guard.os, "readlink", return_value="different"), \
             mock.patch.object(guard.socket, "if_nameindex", return_value=[(1, "lo")]), \
             mock.patch.object(guard.socket, "socket", return_value=probe):
            with self.assertRaisesRegex(guard.GuardError, "Direct outbound"):
                guard._verify_network("host", 12345)

    def test_wsl_config_requires_interop_off(self):
        import io
        wsl = mock.Mock(release="6.6.0-microsoft-standard-WSL2")
        with mock.patch.object(guard, "_is_wsl", return_value=True), \
             mock.patch.object(guard.os, "uname", return_value=wsl), \
             mock.patch.object(guard.Path, "open", return_value=io.StringIO(
                 "[interop]\nenabled=true\nappendWindowsPath=false\n")):
            with self.assertRaisesRegex(guard.GuardError, "Disable Windows interop"):
                guard._validate_wsl()

    def test_wsl_config_rejects_live_interop_socket(self):
        import io
        wsl = mock.Mock(release="6.6.0-microsoft-standard-WSL2")
        with mock.patch.object(guard, "_is_wsl", return_value=True), \
             mock.patch.object(guard.os, "uname", return_value=wsl), \
             mock.patch.dict(guard.os.environ, {"WSL_INTEROP": "/run/WSL/1_interop"}), \
             mock.patch.object(guard.Path, "is_socket", return_value=True), \
             mock.patch.object(guard.Path, "open", return_value=io.StringIO(
                 "[interop]\nenabled=false\nappendWindowsPath=false\n")):
            with self.assertRaisesRegex(guard.GuardError, "Disable Windows interop"):
                guard._validate_wsl()

    def test_namespace_argv(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as temp:
            state = Path(temp) / "state"
            state.mkdir(mode=0o700)
            original_readlink = os.readlink
            def fake_readlink(path, *args, **kwargs):
                if str(path) == "/proc/self/ns/net":
                    return "host"
                return original_readlink(path, *args, **kwargs)
            with mock.patch.object(guard.os, "readlink", side_effect=fake_readlink), \
                 mock.patch.object(guard, "_is_wsl", return_value=False):
                args = guard._namespace_command("/usr/bin/bwrap", state, state / "helper",
                                                state / "socket", 12345, ["cli", "--flag"])
            for flag in ("--unshare-net", "--unshare-user", "--disable-userns",
                         "--unshare-pid", "--die-with-parent"):
                self.assertIn(flag, args)
            self.assertNotIn("--share-net", args)
            self.assertEqual(args[-2:], ["cli", "--flag"])

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("bwrap"),
                         "requires Linux bubblewrap")
    def test_actual_namespace_blocks_direct_network_and_reaches_proxy(self):
        # Build our own fake policy proxy, no external requests or credentials.
        # Unsupported user namespaces are explicitly skipped, never assumed safe.
        available = subprocess.run(
            [shutil.which("bwrap"), "--unshare-user", "--disable-userns", "--unshare-net",
             "--unshare-pid", "--bind", "/", "/", "--proc", "/proc", "--", "/bin/true"],
            capture_output=True, timeout=10)
        if available.returncode:
            self.skipTest("bubblewrap user/network namespaces unavailable")
        proxy = _FakeProxy(("127.0.0.1", 0), _Block)
        with tempfile.TemporaryDirectory() as temp, guard._serving(proxy):
            with guard.guard(proxy.server_address[1], [sys.executable, "-c", "print('CLI_OK')"],
                             Path(temp)) as args:
                result = subprocess.run(args, capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("direct TCP/UDP blocked", result.stderr)
            self.assertIn("CLI_OK", result.stdout)


if __name__ == "__main__":
    unittest.main()
