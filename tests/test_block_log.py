"""Audit log concurrency tests; no mitmproxy installation or network needed."""
import json
import multiprocessing
import os
import stat
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

# Use a minimal stand-in only when the optional proxy runtime is unavailable.
try:
    import mitmproxy
except ImportError:
    mitmproxy = types.ModuleType('mitmproxy')
    mitmproxy.http = types.SimpleNamespace(HTTPFlow=object)
    sys.modules['mitmproxy'] = mitmproxy

from ai_privacy_filter.filter_addon import ConcurrentBlockLog, Filter


def parallel_writer(path, worker, count, limit, start):
    log = ConcurrentBlockLog(path, max_bytes=limit)
    if not start.wait(10):
        raise RuntimeError('writer startup timeout')
    for i in range(count):
        log.write({'worker': worker, 'index': i})


class FakeFlow:
    def __init__(self, **overrides):
        data = dict(host='api.anthropic.com', method='POST',
                    path='/v1/sessions/a-private-session?token=PRIVATE_QUERY#PRIVATE_FRAGMENT',
                    headers={'Authorization': 'Bearer PRIVATE_HEADER'},
                    content=b'PRIVATE_BODY')
        data.update(overrides)
        self.request = types.SimpleNamespace(**data)
        self.response = None


class TestBlockLog(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'blocked.jsonl'
        self.assertEqual(stat.S_IMODE(self.path.parent.stat().st_mode), 0o700)

    def run_parallel(self, workers, count, limit):
        ctx = multiprocessing.get_context('spawn')
        start = ctx.Event()
        processes = [ctx.Process(target=parallel_writer,
                                 args=(self.path, i, count, limit, start))
                     for i in range(workers)]
        try:
            for p in processes:
                p.start()
            start.set()
            for p in processes:
                p.join(30)
                self.assertEqual(p.exitcode, 0)
        finally:
            for p in processes:
                if p.is_alive():
                    p.terminate()
                    p.join()

    def records(self):
        result = []
        log_paths = [self.path.with_name(self.path.name + f'.{i}')
                     for i in (3,2,1)] + [self.path]
        for file in log_paths:
            if file.exists():
                raw = file.read_bytes()
                self.assertTrue(raw.endswith(b'\n'))
                self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)
                result.extend(json.loads(line) for line in raw.splitlines())
        return result

    def test_concurrent_all_records_preserved_in_single_log(self):
        self.run_parallel(workers=6, count=120, limit=1024*1024)
        actual = self.records()
        self.assertEqual(len(actual), 720)
        self.assertEqual({(r['worker'],r['index']) for r in actual},
                         {(w,i) for w in range(6) for i in range(120)})
        lock = self.path.with_name(self.path.name + '.lock')
        self.assertEqual(stat.S_IMODE(lock.stat().st_mode), 0o600)

    def test_concurrent_rotation_retains_only_four_complete_files(self):
        limit = 512
        self.run_parallel(workers=5, count=300, limit=limit)
        expected = {self.path.name, *[self.path.name+f'.{i}' for i in (1,2,3)]}
        actual_files = {p.name for p in self.path.parent.glob('*.jsonl*')
                        if not p.name.endswith('.lock')}
        self.assertEqual(expected, actual_files)
        for name in actual_files:
            self.assertLessEqual((self.path.parent/name).stat().st_size, limit)
        records = self.records()
        keys = [(r['worker'],r['index']) for r in records]
        self.assertEqual(len(keys),len(set(keys)))
        for worker in range(5):
            seq=[i for w,i in keys if w==worker]
            self.assertEqual(seq, sorted(seq))
            if seq:
                self.assertEqual(seq[-1],299)

    def test_bad_symlink_lock_or_log_does_not_overwrite_target(self):
        target = self.path.parent/'private.txt'
        target.write_bytes(b'original')
        lock = self.path.with_name(self.path.name+'.lock')
        lock.symlink_to(target)
        log=ConcurrentBlockLog(self.path)
        with self.assertRaises(OSError):
            log.write({'worker':1})
        lock.unlink()
        self.path.symlink_to(target)
        with self.assertRaises(OSError):
            log.write({'worker':1})
        self.assertEqual(target.read_bytes(),b'original')

    def test_malformed_record_write_error_does_not_change_denial(self):
        with mock.patch.dict(os.environ,{'AI_FILTER_BLOCK_LOG':str(self.path)}):
            filt=Filter()
        filt.audit=mock.Mock()
        filt.audit.write.side_effect=OSError('synthetic log write failure')
        response=types.SimpleNamespace(status_code=403)
        fake_http=types.SimpleNamespace(HTTPFlow=FakeFlow,
            Response=types.SimpleNamespace(make=lambda *_:response))
        with mock.patch('ai_privacy_filter.filter_addon.http', fake_http):
            flow=FakeFlow()
            filt.blocked(flow,'telemetry')
        self.assertEqual(flow.response.status_code,403)

    def test_audit_secrecy_and_generated_session_prefix(self):
        token='acde01234567aabbccddeeff11223344'
        with mock.patch.dict(os.environ,{'AI_FILTER_BLOCK_LOG':str(self.path),
                                          'AI_FILTER_SESSION_ID':token}):
            filt=Filter()
        fake_http=types.SimpleNamespace(HTTPFlow=FakeFlow)
        with mock.patch('ai_privacy_filter.filter_addon.http', fake_http):
            filt.audit_block(FakeFlow(),'unlisted-route')
            filt.audit_block(FakeFlow(host='sk-secretHOST.example.com',
                                       path='/api/telemetry/sk-testSECRET?query=PRIVATE_QUERY'),
                             'telemetry')
        raw=self.path.read_text()
        for secret in ('PRIVATE_QUERY','PRIVATE_FRAGMENT','PRIVATE_HEADER','PRIVATE_BODY',
                       'a-private-session','sk-testSECRET','sk-secretHOST',token):
            self.assertNotIn(secret,raw)
        first,second=self.records()
        self.assertEqual(set(first), {'time','method','host','path','reason','session'})
        self.assertEqual(first['session'],token[:12])
        self.assertEqual(first['host'],'api.anthropic.com')
        self.assertEqual(first['path'],'/v1/sessions/[redacted]')
        self.assertEqual(second['path'],'/api/telemetry/[redacted]')
        self.assertEqual(second['host'],'[redacted].example.com')

    def test_catalog_get_allows_empty_body_only_and_no_upgrade(self):
        with mock.patch.dict(os.environ,{'AI_FILTER_BLOCK_LOG':str(self.path),'AI_FILTER_PROVIDER':'claude'}):
            filt=Filter()
        response=types.SimpleNamespace(status_code=403)
        fake_http=types.SimpleNamespace(HTTPFlow=FakeFlow,
            Response=types.SimpleNamespace(make=lambda *_:response))
        for host,path in [('api.anthropic.com','/v1/mcp_servers?limit=1000'),
                          ('api.anthropic.com','/api/hello'),
                          ('platform.claude.com','/v1/oauth/hello')]:
            def flow(headers=None, body=b''):
                return FakeFlow(host=host,pretty_host=host,path=path,method='GET',
                                port=443,scheme='https',headers=headers or {},raw_content=body)
            with mock.patch('ai_privacy_filter.filter_addon.http',fake_http):
                valid=flow()
                filt.requestheaders(valid)
                filt.request(valid)
                self.assertIsNone(valid.response)
                for headers in ({'content-length':'20'},{'transfer-encoding':'chunked'},{'upgrade':'websocket'}):
                    bad=flow(headers)
                    filt.requestheaders(bad)
                    self.assertEqual(bad.response.status_code,403)
                for body in (b'PRIVATE_BODY',None):
                    bad=flow(body=body)
                    filt.requestheaders(bad)
                    self.assertIsNone(bad.response)
                    filt.request(bad)
                    self.assertEqual(bad.response.status_code,403)
        self.assertNotIn('PRIVATE_BODY',self.path.read_text())

    def test_arbitrary_session_environment_not_written(self):
        with mock.patch.dict(os.environ,{'AI_FILTER_BLOCK_LOG':str(self.path),
                                          'AI_FILTER_SESSION_ID':'PRIVATE_USER_SUPPLIED'}):
            filt=Filter()
        with mock.patch('ai_privacy_filter.filter_addon.http',types.SimpleNamespace(HTTPFlow=FakeFlow)):
            filt.audit_block(FakeFlow(),'telemetry')
        self.assertNotIn('session',self.records()[0])
        self.assertNotIn('PRIVATE_USER_SUPPLIED',self.path.read_text())


if __name__=='__main__':
    unittest.main()
