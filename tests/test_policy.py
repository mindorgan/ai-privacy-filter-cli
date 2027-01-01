import unittest
from ai_privacy_filter.policy import decision, host_allowed
class TestPolicy(unittest.TestCase):
    def check(self, expected, host, method, path, **kwargs):
        self.assertEqual(decision(host,method,path,**kwargs)[0],expected,(host,method,path))
    def test_model_calls(self):
        for host,method,path in [
            ('api.openai.com','POST','/v1/responses'),
            ('chatgpt.com','POST','/backend-api/codex/responses'),
            ('api.anthropic.com','POST','/v1/messages?beta=true'),
            ('api.anthropic.com','POST','/v1/messages/count_tokens'),
            ('generativelanguage.googleapis.com','POST','/v1beta/models/gemini-test:streamGenerateContent?alt=sse'),
            ('cloudcode-pa.googleapis.com','POST','/v1internal:streamGenerateContent'),
            ('aicode.googleapis.com','POST','/v1internal:retrieveUserQuota'),
            ('oauth2.googleapis.com','POST','/token')]:
            self.check(True,host,method,path)
    def test_telemetry_and_unknown(self):
        for host,method,path in [
            ('chatgpt.com','POST','/backend-api/wham/analytics-events/events'),
            ('chatgpt.com','POST','/backend-api/codex/analytics-events/events'),
            ('chatgpt.com','POST','/backend-api/new-hidden-upload'),
            ('chatgpt.com','POST','/backend-api/conversation'),
            ('claude.ai','POST','/api/organizations/00000000-0000-0000-0000-000000000000/chat_conversations'),
            ('api.oaistatsig.com','POST','/v1/log_event'),
            ('api.anthropic.com','POST','/api/event_logging/v2/batch'),
            ('browser-intake-us5-datadoghq.com','POST','/api/v2/rum'),
            ('cloudcode-pa.googleapis.com','POST','/v1internal:recordCodeAssistMetrics'),
            ('play.googleapis.com','POST','/log'),
            ('telemetry.googleapis.com','POST','/v1/logs'),
            ('aicode.googleapis.com','POST','/v1internal:unknown'),
            ('gemini.google.com','POST','/_/BardChatUi/data/batchexecute'),
            ('api.openai.com.evil.test','POST','/v1/responses'),
            ('api.openai.com','POST','/v1/responses/../telemetry'),
            ('api.openai.com','POST','/v1%2Fresponses'),
            ('api.openai.com','GET','/v1/responses'),
            ('api.openai.com','POST','/v1/responses/extra')]:
            self.check(False,host,method,path)
    def test_provider_scope(self):
        self.check(True,'api.anthropic.com','POST','/v1/messages',provider='claude')
        self.check(False,'api.openai.com','POST','/v1/responses',provider='claude')
        self.check(True,'daily-cloudcode-pa.googleapis.com','POST','/v1internal:streamGenerateContent',provider='antigravity')
        self.check(False,'api.anthropic.com','POST','/v1/messages',provider='antigravity')
        self.check(False,'s-cdn.anthropic.com','GET','/images/123.gif',provider='claude')
    def test_managed_policy_fetches_not_telemetry(self):
        for provider,host,path in [
            ('claude','api.anthropic.com','/api/claude_code/settings'),
            ('claude','api.anthropic.com','/api/claude_code/policy_limits'),
            ('claude-remote','api.anthropic.com','/api/claude_code/settings'),
            ('chatgpt','chatgpt.com','/backend-api/wham/config/bundle'),
            ('chatgpt','chatgpt.com','/backend-api/wham/config/requirements'),
        ]:
            self.check(True,host,'GET',path,provider=provider)
            self.check(False,host,'POST',path,provider=provider)
            self.check(False,host,'GET',path+'/unknown',provider=provider)
        self.check(False,'chatgpt.com','GET','/backend-api/wham/config/unknown',provider='chatgpt')
        self.check(False,'api.anthropic.com','POST','/v1/code/sessions',provider='claude')
        self.check(False,'api.anthropic.com','POST','/api/event_logging/v2/batch',provider='claude')
        self.check(False,'chatgpt.com','POST','/backend-api/wham/analytics-events/events',provider='chatgpt')
    def test_claude_first_run_hello_get_only(self):
        for host,path in [('api.anthropic.com','/api/hello'),
                          ('platform.claude.com','/v1/oauth/hello')]:
            for provider in ('claude','claude-remote','cross-provider'):
                self.assertEqual(decision(host,'GET',path,provider=provider),(True,'catalog-readonly'))
                for method,route in [('POST',path),('HEAD',path),('GET',path+'?secret=private'),('GET',path+'/extra')]:
                    self.check(False,host,method,route,provider=provider)
            for provider in ('chatgpt','antigravity'):
                self.check(False,host,'GET',path,provider=provider)
        self.check(False,'auth.openai.com','POST','/api/accounts/deviceauth/usercode',provider='chatgpt')
        self.check(False,'auth.openai.com','POST','/api/accounts/deviceauth/token',provider='chatgpt')
    def test_explicit_cross_provider_scope(self):
        for host,method,path in [
            ('api.anthropic.com','POST','/v1/messages'),
            ('chatgpt.com','POST','/backend-api/codex/responses'),
            ('api.openai.com','POST','/v1/responses'),
            ('cloudcode-pa.googleapis.com','POST','/v1internal:streamGenerateContent'),
        ]:
            self.check(True,host,method,path,provider='cross-provider')
        for host,method,path in [
            ('api.anthropic.com','POST','/v1/code/sessions'),
            ('api.anthropic.com','POST','/api/event_logging/v2/batch'),
            ('chatgpt.com','POST','/backend-api/wham/analytics-events/events'),
            ('cloudcode-pa.googleapis.com','POST','/v1internal:recordCodeAssistMetrics'),
            ('chatgpt.com','POST','/backend-api/unknown'),
            ('unknown.invalid','POST','/v1/responses'),
        ]:
            self.check(False,host,method,path,provider='cross-provider')
        self.check(False,'chatgpt.com','POST','/backend-api/codex/responses',provider='claude')
        self.check(False,'api.anthropic.com','POST','/v1/messages',provider='chatgpt')
    def test_readonly_plugin_and_mcp_catalogs(self):
        org='12345678-1234-1234-1234-123456789abc'
        cases=[
            ('claude','api.anthropic.com',f'/api/oauth/organizations/{org}/plugins/list-plugins?enabled_only=true&compact=true'),
            ('claude','api.anthropic.com',f'/api/oauth/organizations/{org}/skills/list-skills?include_wiggle_skills=true'),
            ('claude','api.anthropic.com',f'/api/oauth/organizations/{org}/marketplaces'),
            ('claude','api.anthropic.com','/api/directory/server-urls'),
            ('claude','api.anthropic.com','/v1/mcp_servers?limit=1000&include_additional_installs=true'),
            ('chatgpt','chatgpt.com','/backend-api/ps/plugins/installed?limit=200&includeDisplayAssets=false'),
            ('chatgpt','chatgpt.com','/backend-api/ps/plugins/suggested/codex?scope=GLOBAL&includeInstalled=false'),
            ('chatgpt','chatgpt.com','/backend-api/ps/plugins/list?scope=WORKSPACE&limit=200'),
            ('chatgpt','chatgpt.com','/backend-api/ps/plugins/workspace/shared?limit=200'),
            ('antigravity','www.gstatic.com','/antigravity/plugins/marketplace.json'),
            ('antigravity','www.gstatic.com','/antigravity/plugins-partners/marketplace.json'),
        ]
        for provider,host,path in cases:
            result=decision(host,'GET',path,provider=provider)
            self.assertEqual(result,(True,'catalog-readonly'),(host,path))
            self.check(True,host,'GET',path,provider='cross-provider')
            self.check(False,host,'POST',path,provider=provider)
            self.check(False,host,'DELETE',path,provider=provider)
            self.check(False,host,'GET',path+('&' if '?' in path else '?')+'secret=private',provider=provider)
            self.check(False,host,'GET',path.split('?')[0]+'/extra',provider=provider)
        self.check(False,'api.anthropic.com','GET','/v1/mcp_servers?limit=1000&limit=1000',provider='claude')
        self.check(False,'api.anthropic.com','GET','/v1/mcp_servers?limit=8000000',provider='claude')
        self.check(False,'api.anthropic.com','GET',f'/api/oauth/organizations/{org}/skills/list-skills?entrypoint=secret',provider='claude')
        self.check(False,'api.anthropic.com','GET','/api/oauth/organizations/not-a-uuid/plugins/list-plugins',provider='claude')
        self.check(False,'api.anthropic.com','POST','/api/artifacts/mcp',provider='claude')
        for query in ('limit=100000','pageToken=private','collection=private','includeDownloadUrls=true','scope=unknown'):
            self.check(False,'chatgpt.com','GET','/backend-api/ps/plugins/installed?'+query,provider='chatgpt')
        self.assertEqual(decision('chatgpt.com','POST','/backend-api/ps/mcp',provider='chatgpt'),(True,'mcp-control'))
        self.check(False,'chatgpt.com','POST','/backend-api/ps/plugins/install',provider='chatgpt')
        self.check(False,'www.gstatic.com','GET','/antigravity/plugins/another.json',provider='antigravity')
        self.check(False,'www.gstatic.com','GET','/antigravity/plugins/marketplace.json',provider='claude')
        self.check(False,'mcp.example.com','POST','/mcp',provider='cross-provider')
    def test_transport(self):
        self.check(False,'api.openai.com','POST','/v1/responses',scheme='http')
        self.check(False,'api.openai.com','POST','/v1/responses',port=444)
        self.assertFalse(host_allowed('unknown.test'))
        self.assertTrue(host_allowed('api.openai.com',443))
if __name__=='__main__':
    unittest.main(verbosity=2)
