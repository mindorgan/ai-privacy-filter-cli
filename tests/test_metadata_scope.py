import json
import unittest
from ai_privacy_filter.metadata_scope import MetadataScope
from ai_privacy_filter.policy import decision

def raw(value):
    return json.dumps(value).encode()

def rpc(method, params=None, id=1):
    data={'jsonrpc':'2.0','method':method}
    if id is not None: data['id']=id
    if params is not None: data['params']=params
    return raw(data)

class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.scope=MetadataScope()
        self.path='/backend-api/connectors/directory/list'
        self.init=rpc('initialize',{'protocolVersion':'2025-06-18',
             'clientInfo':{'name':'codex-mcp-client','version':'0.180.0','title':'Codex'},
             'capabilities':{'elicitation':{}}})
    def test_policy_requires_body_validation(self):
        self.assertEqual(decision('chatgpt.com','POST','/backend-api/ps/apps/batch',provider='chatgpt'),(True,'metadata-post'))
        self.assertEqual(decision('chatgpt.com','POST','/backend-api/ps/mcp',provider='cross-provider'),(True,'mcp-control'))
        self.assertFalse(decision('chatgpt.com','POST','/backend-api/ps/mcp?arbitrary=private',provider='chatgpt')[0])
        self.assertFalse(decision('chatgpt.com','POST','/backend-api/ps/mcp',provider='claude')[0])
    def test_directory_only_tracked_ids_and_tokens(self):
        query=self.path+'?external_logos=true&token=opaque-123'
        self.assertFalse(self.scope.directory_allowed(query))
        body=raw({'app_ids':['app_example'],'include_tools':True})
        self.assertFalse(self.scope.batch_allowed(body))
        self.scope.learn_directory(self.path,raw({'apps':[{'id':'app_example','description':'PRIVATE DESCRIPTION'}],
                                                 'nextToken':'opaque-123'}))
        self.assertTrue(self.scope.directory_allowed(query))
        self.assertTrue(self.scope.batch_allowed(body))
        self.assertFalse(self.scope.directory_allowed('/backend-api/connectors/directory/list_workspace?external_logos=true&token=opaque-123'))
        self.assertFalse(self.scope.batch_allowed(raw({'app_ids':['unknown'],'include_tools':False})))
        self.assertFalse(self.scope.batch_allowed(raw({'app_ids':['app_example'],'include_tools':True,'prompt':'PRIVATE'})))
        self.assertFalse(self.scope.batch_allowed(raw({'app_ids':['app_example'],'include_tools':'true'})))
        self.assertFalse(self.scope.batch_allowed(b'{"app_ids":["app_example"],"include_tools":true,"include_tools":false}'))
        self.assertNotIn('app_example',repr(self.scope.app_ids))
    def test_mcp_handshake_and_list_only(self):
        self.assertEqual(self.scope.mcp_post_method(self.init,{}),'initialize')
        self.assertIsNone(self.scope.mcp_post_method(rpc('tools/list'),{}))
        self.scope.learn_mcp_init({'mcp-session-id':'test-session'})
        headers={'mcp-session-id':'test-session'}
        self.assertEqual(self.scope.mcp_post_method(rpc('notifications/initialized',id=None),headers),'notifications/initialized')
        self.assertEqual(self.scope.mcp_post_method(rpc('tools/list',{'_meta':{'x-codex-turn-metadata':{'model':'gpt-6.2-sol'}}}),headers),'tools/list')
        self.assertEqual(self.scope.mcp_post_method(rpc('ping'),headers),'ping')
        for method in ('tools/call','resources/read','prompts/get','sampling/createMessage','notifications/message'):
            self.assertIsNone(self.scope.mcp_post_method(rpc(method,{'args':'PRIVATE'}),headers),method)
        for body in (rpc('tools/list',{'cursor':'PRIVATE'}),rpc('tools/list',{'_meta':{'x-codex-turn-metadata':{'model':'secret'}}}),
                     raw({'jsonrpc':'2.0','id':'SECRET','method':'tools/list'}),b'[{"jsonrpc":"2.0","id":1,"method":"tools/list"}]',
                     b'{"jsonrpc":"2.0","id":1,"method":"tools/list","method":"tools/call"}'):
            self.assertIsNone(self.scope.mcp_post_method(body,headers))
        self.assertIsNone(self.scope.mcp_post_method(rpc('tools/list'),{**headers,'mcp-method':'tools/call'}))
        self.assertIsNone(self.scope.mcp_post_method(rpc('tools/list'),{**headers,'mcp-param-data':'PRIVATE'}))
        self.assertIsNone(self.scope.mcp_post_method(rpc('tools/list'),{'mcp-session-id':'arbitrary'}))
        self.assertTrue(self.scope.mcp_http_allowed('GET',headers))
        self.assertTrue(self.scope.mcp_http_allowed('DELETE',headers))
        self.assertFalse(self.scope.mcp_http_allowed('GET',{**headers,'last-event-id':'private'}))
        self.scope.forget_mcp(headers)
        self.assertFalse(self.scope.mcp_http_allowed('DELETE',headers))
    def test_malformed_init_and_stateless_connection(self):
        bad=json.loads(self.init)
        bad['params']['clientInfo']['name']='private'
        self.assertIsNone(self.scope.mcp_post_method(raw(bad),{}))
        bad=json.loads(self.init)
        bad['params']['capabilities']['experimental']={'private':'secret'}
        self.assertIsNone(self.scope.mcp_post_method(raw(bad),{}))
        self.scope.learn_mcp_init({})
        self.assertEqual(self.scope.mcp_post_method(rpc('tools/list'),{}),'tools/list')
        self.assertFalse(self.scope.mcp_http_allowed('GET',{}))
if __name__=='__main__':unittest.main()
