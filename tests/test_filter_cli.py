import tempfile
import contextlib
import io
import queue
import threading
import time
import socket
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from ai_privacy_filter import filter_cli as f

class FilterLauncherTests(unittest.TestCase):
    def test_all_providers(self):
        with patch.object(f,'executable',side_effect=lambda p:p):
            cmd,env,policy=f.command_for('claude',['--resume'])
            self.assertEqual(cmd,['claude','--resume'])
            self.assertEqual(env['DISABLE_TELEMETRY'],'1')
            self.assertEqual(policy,'claude')
            self.assertEqual(f.command_for('codex',['resume'])[0],['codex','-c','analytics.enabled=false','resume'])
            self.assertEqual(f.command_for('antigravity',['-c'])[0],['antigravity','--no-server','-c'])
            self.assertEqual(f.command_for('claude',['--privacy-remote','my session'])[2],'claude-remote')
    def test_daemon_modes_rejected(self):
        for provider,args in [('claude',['--remote-control']),('codex',['remote-control']),('codex',['app-server']),('antigravity',['--server'])]:
            with self.assertRaises(f.FilterError): f.command_for(provider,args)
    def test_unknown_os(self):
        with patch.object(f.sys,'platform','win32'):
            with self.assertRaises(f.FilterError): f.supported()
    def test_busy_port_never_launches(self):
        with patch.object(f,'listening',return_value=True),patch.object(f,'command_for',return_value=([],{},'claude')),patch.object(f,'proxy_command',return_value=[]),patch.object(f.subprocess,'Popen') as popen:
            reservation=MagicMock()
            with self.assertRaises(f.FilterError):
                f.run_session('claude',[],Path('/nonexistent'),port=18765,session_id='a'*32,reservation=reservation)
            reservation.close.assert_called_once()
            popen.assert_not_called()
    def test_proxy_command_pinned(self):
        with patch.object(f.shutil,'which',side_effect=lambda name:'/tmp/uvx' if name=='uvx' else None):
            cmd=f.proxy_command(18765,Path('/tmp/test'))
            self.assertIn('mitmproxy==12.3.2',cmd)
            self.assertIn('ssl_insecure=false',cmd)
            self.assertIn('127.0.0.1',cmd)
    def test_stop_no_running_session(self):
        with tempfile.TemporaryDirectory() as d,patch.object(f,'BASE',Path(d)):
            self.assertEqual(f.stop('claude'),0)
    def test_stop_all_takes_single_snapshot(self):
        with patch.object(f,'stop',return_value=0) as stop:
            self.assertEqual(f.main(['stop','all']),0)
            stop.assert_called_once_with('all')

    def test_concurrent_same_provider_and_targeted_stop(self):
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
                probe.bind(("127.0.0.1",0))
        except PermissionError:
            self.skipTest("runner prohibits loopback listener; run in a normal host shell")
        with tempfile.TemporaryDirectory() as d,patch.object(f,'BASE',Path(d)):
            seen=queue.Queue()
            outcomes=queue.Queue()
            shutdown=threading.Event()

            def synthetic(provider,args,stop_file,check,*,port,session_id,reservation,cross=False):
                # Keep an OS bound socket to model independent reservations.
                seen.put((provider,session_id,port))
                while not stop_file.exists() and not shutdown.is_set():
                    time.sleep(.01)
                return 130

            def launch(provider):
                try:
                    outcomes.put((provider,f.run(provider,[],check=True)))
                except BaseException as exc:
                    outcomes.put((provider,exc))

            with patch.object(f,'run_session',side_effect=synthetic):
                threads=[threading.Thread(target=launch,args=(provider,)) for provider in ('claude','claude','codex','antigravity')]
                try:
                    for thread in threads: thread.start()
                    sessions=[seen.get(timeout=5) for _ in threads]
                    ids={session[1] for session in sessions}
                    ports={session[2] for session in sessions}
                    self.assertEqual(len(ids),4)
                    self.assertEqual(len(ports),4)
                    capture=io.StringIO()
                    with contextlib.redirect_stdout(capture):
                        self.assertEqual(f.status(),0)
                    for provider,session_id,port in sessions:
                        self.assertIn(session_id,capture.getvalue())
                        self.assertIn(str(port),capture.getvalue())
                    target=next(s for s in sessions if s[0]=='claude')
                    self.assertEqual(f.stop('claude',target[1]),0)
                    self.assertEqual(outcomes.get(timeout=5),('claude',130))
                    capture=io.StringIO()
                    with contextlib.redirect_stdout(capture):
                        f.status()
                    self.assertNotIn(target[1],capture.getvalue())
                    for _,token,_ in sessions:
                        if token!=target[1]: self.assertIn(token,capture.getvalue())
                    self.assertEqual(f.stop('all'),0)
                    other=[outcomes.get(timeout=5) for _ in range(3)]
                    self.assertEqual(sorted(other),sorted([('claude',130),('codex',130),('antigravity',130)]))
                finally:
                    shutdown.set()
                    for thread in threads: thread.join(timeout=5)
            self.assertFalse(list((Path(d)/'runtime-sessions').glob('s-*')))

    def test_legacy_exclusive_lock_blocks_new_session_but_can_stop(self):
        with tempfile.TemporaryDirectory() as d,patch.object(f,'BASE',Path(d)):
            state=Path(d)/'runtime';state.mkdir(mode=0o700)
            token='f'*32
            with f.lock_file(state/'session.lock') as lock:
                f.fcntl.flock(lock,f.fcntl.LOCK_EX|f.fcntl.LOCK_NB)
                (state/'active').write_text(token)
                with self.assertRaisesRegex(f.FilterError,'legacy'):
                    f.run('claude',[],check=True)
                capture=io.StringIO()
                with contextlib.redirect_stdout(capture):
                    f.status('claude')
                self.assertIn(token,capture.getvalue())
                def finish():
                    marker=state/('stop.'+token)
                    for _ in range(500):
                        if marker.exists():
                            (state/'active').unlink()
                            f.fcntl.flock(lock,f.fcntl.LOCK_UN)
                            return
                        time.sleep(.01)
                thread=threading.Thread(target=finish);thread.start()
                self.assertEqual(f.stop('claude',token),0)
                thread.join(5)
                self.assertFalse(thread.is_alive())

    def test_cross_provider_opt_in_parsing(self):
        with patch.dict(f.os.environ,{},clear=True):
            self.assertEqual(f.cross_requested(['--resume']),(['--resume'],False))
            self.assertEqual(f.cross_requested([f.CROSS_PROVIDER_ARG,'--resume']),(['--resume'],True))
            with self.assertRaises(f.FilterError):
                f.cross_requested(['--resume',f.CROSS_PROVIDER_ARG])
            with self.assertRaises(f.FilterError):
                f.cross_requested([f.CROSS_PROVIDER_ARG,'--privacy-remote'])
        with patch.dict(f.os.environ,{f.CROSS_PROVIDER_ENV:'1'},clear=True):
            self.assertEqual(f.cross_requested(['hello']),(['hello'],True))
            with self.assertRaises(f.FilterError):
                f.cross_requested(['--privacy-remote'])

    def test_marker_spoof_never_falls_back_to_registration(self):
        with patch.dict(f.os.environ,{f.PARENT_SCOPE_ENV:'not-json'}),patch.object(f,'register') as register:
            with self.assertRaisesRegex(f.FilterError,'Invalid inherited'):
                f.run('claude',['hello'])
            register.assert_not_called()

    def test_nested_parent_loss_closes_child(self):
        @contextlib.contextmanager
        def scope(provider):
            yield {'id':'a'*32,'port':12345},MagicMock(),Path('/unused'),{},'claude'
        child=MagicMock()
        child.poll.return_value=None
        with patch.dict(f.os.environ,{},clear=True),patch.object(f,'inherited_scope',side_effect=scope),patch.object(f,'command_for',return_value=(['fake-claude'],{},'claude')),patch.object(f,'parent_running',side_effect=[True,False]),patch.object(f.subprocess,'Popen',return_value=child),patch.object(f,'stop_process') as stop:
            self.assertEqual(f.run_nested('claude',['hello'],False),130)
            stop.assert_called_with(child)

    def test_nested_flag_cannot_widen_parent(self):
        @contextlib.contextmanager
        def scope(provider):
            yield {'id':'a'*32,'port':12345},MagicMock(),Path('/unused'),{},'claude'
        with patch.dict(f.os.environ,{},clear=True),patch.object(f,'inherited_scope',side_effect=scope),patch.object(f.subprocess,'Popen') as popen:
            with self.assertRaisesRegex(f.FilterError,'cannot widen'):
                f.run_nested('claude',[f.CROSS_PROVIDER_ARG,'hello'],False)
            popen.assert_not_called()

    def test_nested_parent_loss_before_child_launch(self):
        @contextlib.contextmanager
        def scope(provider):
            yield {'id':'a'*32,'port':12345},MagicMock(),Path('/unused'),{},'claude'
        with patch.dict(f.os.environ,{},clear=True),patch.object(f,'inherited_scope',side_effect=scope),patch.object(f,'command_for',return_value=(['fake-claude'],{},'claude')),patch.object(f,'parent_running',return_value=False),patch.object(f.subprocess,'Popen') as popen:
            with self.assertRaisesRegex(f.FilterError,'stopped before nested launch'):
                f.run_nested('claude',['hello'],False)
            popen.assert_not_called()

    def test_cross_provider_proxy_probe_checks_three_telemetry_paths(self):
        with patch.object(f.shutil,'which',return_value='/usr/bin/curl'):
            args=f.proxy_test_command(12345,Path('/tmp/ca.pem'),f.CROSS_PROVIDER_POLICY)
            self.assertEqual(len([v for v in args if v.startswith('https://')]),3)

    def test_invalid_targeted_stop_cannot_create_marker(self):
        with tempfile.TemporaryDirectory() as d,patch.object(f,'BASE',Path(d)):
            with self.assertRaises(f.FilterError):
                f.stop('claude','../../elsewhere')
            self.assertFalse((Path(d)/'runtime-sessions').exists())
