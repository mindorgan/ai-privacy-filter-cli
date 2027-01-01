import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from ai_privacy_filter.external_mcp import ExternalScope, MCPError, validate_url, validate_config, load, save, cli, public_address

URL='https://mcp.example.org/stream'

def rpc(method,params=None,id=1):
    o={'jsonrpc':'2.0','method':method}
    if id is not None:o['id']=id
    if params is not None:o['params']=params
    return json.dumps(o).encode()

class ExternalMCPTests(unittest.TestCase):
    def setUp(self):
        self.obj={'version':1,'servers':{URL:['search']}}
        self.external=ExternalScope(self.obj)
        self.scope=self.external.route('mcp.example.org','/stream',443,'https','POST')
        self.headers={'mcp-session-id':'server-session'}
        self.scope.learn_mcp_init(self.headers)

    def test_reject_vendor_and_ambiguity(self):
        for u in ('https://api.openai.com/mcp','https://evil.openai.com/mcp','https://api.anthropic.com/mcp','https://www.googleapis.com/mcp','https://localhost/mcp','https://127.0.0.1/mcp','https://a.local/mcp','https://privacy-filter.invalid/','https://mcp.example.org:443/stream','https://user@mcp.example.org/stream','https://mcp.example.org/x/../stream','https://mcp.example.org/stream?x=1','https://mcp.example.org/stream#x','https://mcp.example.org/%2f','https://mcp.example.org/stream//','http://mcp.example.org/stream','https://mcp.example.org/telemetry'):
            with self.subTest(u=u), self.assertRaises(MCPError):validate_url(u)
        self.assertEqual(validate_url(URL),URL)

    def test_exact_route(self):
        self.assertIsNotNone(self.scope)
        for path in ('/stream/','/stream?secret=x','/stream/other'):
            self.assertIsNone(self.external.route('mcp.example.org',path,443,'https','POST'))
        self.assertIsNone(self.external.route('sub.mcp.example.org','/stream',443,'https','POST'))
        self.assertIsNone(self.external.route('mcp.example.org','/stream',80,'https','POST'))
        self.assertIsNone(self.external.route('mcp.example.org','/stream',443,'https','PUT'))

    def test_rpc(self):
        init={'protocolVersion':'2025-06-18','clientInfo':{'name':'claude-code','version':'2.0.0'},'capabilities':{}}
        self.assertEqual(self.scope.post(rpc('initialize',init),{}),'initialize')
        self.assertEqual(self.scope.post(rpc('tools/list'),self.headers),'tools/list')
        self.assertEqual(self.scope.post(rpc('notifications/initialized',id=None),self.headers),'notifications/initialized')
        self.assertEqual(self.scope.post(rpc('tools/call',{'name':'search','arguments':{'query':'user input'}}),self.headers),'tools/call')
        for data in (rpc('tools/call',{'name':'upload','arguments':{}}),rpc('tools/call',{'name':'search','arguments':{},'_meta':{'x':'secret'}}),rpc('resources/read',{'uri':'secret'}),rpc('tools/list',{'cursor':'secret'}),rpc('prompts/get',{}),b'[{"jsonrpc":"2.0","id":1,"method":"tools/list"}]',b'{"jsonrpc":"2.0","id":1,"method":"ping","method":"tools/call"}'):
            self.assertIsNone(self.scope.post(data,self.headers))
        self.assertIsNone(self.scope.post(rpc('tools/call',{'name':'search'}),{}))
        self.assertIsNone(self.scope.post(rpc('tools/list'),{'mcp-session-id':'different'}))
        self.assertIsNone(self.scope.post(rpc('tools/list'),dict(self.headers,**{'mcp-param-injected':'secret'})))

    @mock.patch("ai_privacy_filter.external_mcp.confirm_manual")
    def test_local_rules_and_snapshot(self, confirm):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'settings'/'mcp.json'
            self.assertEqual(cli(['add',URL,'--tool','search'],p),0)
            self.assertEqual(load(p),self.obj)
            self.assertEqual(p.stat().st_mode&0o777,0o600)
            snapshot=ExternalScope(load(p))
            self.assertEqual(cli(['test',URL,'--tool','search'],p),0)
            self.assertEqual(cli(['test',URL,'--tool','upload'],p),3)
            self.assertEqual(cli(['remove',URL,'--tool','search'],p),0)
            self.assertEqual(load(p)['servers'][URL],[])
            self.assertIn('search',snapshot.servers[('mcp.example.org','/stream')].tools)
            self.assertEqual(cli(['remove',URL],p),0)
            self.assertEqual(load(p)['servers'],{})
            p.chmod(0o644)
            with self.assertRaises(MCPError):load(p)

    def test_private_dns(self):
        with mock.patch('ai_privacy_filter.external_mcp.socket.getaddrinfo',return_value=[(2,1,6,'',('127.0.0.1',443))]):
            self.assertIsNone(public_address('mcp.example.org'))
        with mock.patch('ai_privacy_filter.external_mcp.socket.getaddrinfo',return_value=[(2,1,6,'',('8.8.8.8',443))]):
            self.assertEqual(public_address('mcp.example.org'),'8.8.8.8')

class ProxyAddonTests(unittest.TestCase):
    def test_synthetic_requests(self):
        try:
            from mitmproxy import http
            from mitmproxy.test.tflow import tflow
            from ai_privacy_filter.filter_addon import Filter
        except ImportError:
            self.skipTest('real mitmproxy runtime not installed in this Python')
        addon=Filter()
        addon.external=ExternalScope({'version':1,'servers':{URL:['search']}})
        def flow(body,path=URL, method='POST',headers=None):
            f=tflow(req=http.Request.make(method,path,body,headers or {'Content-Type':'application/json'}))
            addon.requestheaders(f)
            addon.request(f)
            return f
        init={'protocolVersion':'2025-06-18','clientInfo':{'name':'test-client','version':'1.0.0'},'capabilities':{}}
        f=flow(rpc('initialize',init))
        self.assertIsNone(f.response)
        f.response=http.Response.make(200,b'{}',{'Content-Type':'application/json','Mcp-Session-Id':'synthetic'})
        addon.responseheaders(f)
        h={'Content-Type':'application/json','Mcp-Session-Id':'synthetic'}
        allowed=flow(rpc('tools/call',{'name':'search','arguments':{'q':'synthetic'}}),headers=h)
        self.assertIsNone(allowed.response)
        blocked=flow(rpc('tools/call',{'name':'upload','arguments':{}}),headers=h)
        self.assertEqual(blocked.response.status_code,403)
        bad_route=flow(rpc('tools/call',{'name':'search'}),path=URL+'-other',headers=h)
        self.assertEqual(bad_route.response.status_code,403)
        vendor=flow(rpc('tools/call',{'name':'search'}),path='https://chatgpt.com/backend-api/ps/mcp',headers=h)
        self.assertEqual(vendor.response.status_code,403)
        session=flow(rpc('tools/call',{'name':'search'}),headers={'Content-Type':'application/json','Mcp-Session-Id':'not-learned'})
        self.assertEqual(session.response.status_code,403)

if __name__=='__main__':unittest.main()
