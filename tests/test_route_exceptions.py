import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from ai_privacy_filter.external_mcp import MCPError, confirm_manual, cli as mcp_cli
from ai_privacy_filter.route_exceptions import RouteScope, cli, load, validate_route

URL='https://api.anthropic.com/api/event_logging/v2/batch'

class TestOverrides(unittest.TestCase):
    def test_exact_route(self):
        r=RouteScope({'version':1,'routes':[{'method':'POST','url':URL,'allow_query':False}]})
        host='api.anthropic.com';path='/api/event_logging/v2/batch'
        self.assertTrue(r.allowed(host,path,443,'https','POST'))
        for bad in ((host,path+'?x=1',443,'https','POST'),(host,path+'/',443,'https','POST'),(host,path,443,'https','GET'),(host,path,80,'https','POST'),(host,path,443,'http','POST')):
            self.assertFalse(r.allowed(*bad))
        r=RouteScope({'version':1,'routes':[{'method':'POST','url':URL,'allow_query':True}]})
        self.assertTrue(r.allowed(host,path+'?x=1',443,'https','POST'))
        self.assertFalse(r.allowed(host,path+'?x=1\n',443,'https','POST'))
        self.assertFalse(r.allowed(host,path+'?'+('x'*4097),443,'https','POST'))

    def test_unsafe_url(self):
        for u in ('https://127.0.0.1/a','https://localhost/a','https://privacy-filter.invalid/a','https://a.example.com:443/a','https://u@a.example.com/a','https://a.example.com/a?b=1','https://a.example.com/a#b','https://a.example.com/a/../b','https://a.example.com/%2f','https://*.example.com/a'):
            with self.subTest(u=u),self.assertRaises(MCPError): validate_route('POST',u)
        with self.assertRaises(MCPError):validate_route('CONNECT',URL)

    def test_noninteractive_no_mutation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'route.json'
            with mock.patch('sys.stdin.isatty',return_value=False):
                with self.assertRaises(MCPError):cli(['add','POST',URL],p)
                with self.assertRaises(MCPError):mcp_cli(['add','https://mcp.example.org/mcp'],p)
            self.assertFalse(p.exists())

    def test_confirmation(self):
        with mock.patch('sys.stdin.isatty',return_value=True),mock.patch('sys.stdout.isatty',return_value=True),mock.patch('sys.stderr.isatty',return_value=True),mock.patch.dict(os.environ,{},clear=True):
            with mock.patch('builtins.input',return_value='yes'), self.assertRaises(MCPError):confirm_manual('add','detail','risk')
            with mock.patch('builtins.input',return_value='APPROVE'):confirm_manual('add','detail','risk')
            with mock.patch.dict(os.environ,{'AI_PRIVACY_FILTER_PARENT':'fake'}), mock.patch('builtins.input',return_value='APPROVE'),self.assertRaises(MCPError):confirm_manual('add','detail','risk')

    @mock.patch('ai_privacy_filter.route_exceptions.confirm_manual')
    def test_rules_edit(self,confirm):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'route.json'
            self.assertEqual(cli(['add','POST',URL],p),0)
            self.assertEqual(cli(['test','POST',URL],p),0)
            self.assertEqual(cli(['test','POST',URL,'--allow-query'],p),3)
            self.assertEqual(cli(['add','POST',URL,'--allow-query'],p),0)
            self.assertEqual(cli(['test','POST',URL,'--allow-query'],p),0)
            self.assertEqual(len(load(p)['routes']),1)
            self.assertEqual(cli(['remove','POST',URL],p),0)
            self.assertEqual(load(p)['routes'],[])
            self.assertEqual(confirm.call_count,3)

class ProxyTests(unittest.TestCase):
    def test_override_addon(self):
        try:
            from mitmproxy import http
            from mitmproxy.test.tflow import tflow
            from ai_privacy_filter.filter_addon import Filter
        except ImportError:self.skipTest('mitmproxy not present')
        addon=Filter();addon.routes=RouteScope({'version':1,'routes':[{'method':'POST','url':URL,'allow_query':False}]})
        def flow(url,method='POST',body=b'synthetic',headers=None):
            f=tflow(req=http.Request.make(method,url,body,headers or {}));addon.requestheaders(f);addon.request(f);return f
        self.assertIsNone(flow(URL).response)
        self.assertEqual(flow(URL+'?x=1').response.status_code,403)
        self.assertEqual(flow(URL+'/x').response.status_code,403)
        self.assertEqual(flow(URL,'GET').response.status_code,403)
        self.assertEqual(flow(URL,headers={'Upgrade':'websocket'}).response.status_code,403)

if __name__=='__main__':unittest.main()
