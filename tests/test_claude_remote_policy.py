import unittest
from ai_privacy_filter.policy import decision

class RemotePolicy(unittest.TestCase):
    def test_remote_routes_opt_in_only(self):
        routes = [('POST','/api/eval-authed'),('POST','/v1/code/sessions'),
                  ('POST','/v1/code/sessions/session_example/bridge'),
                  ('GET','/v1/code/sessions/session_example/worker'),
                  ('PUT','/v1/code/sessions/session_example/worker'),
                  ('POST','/v1/code/sessions/session_example/worker/events'),
                  ('POST','/v1/code/sessions/session_example/worker/events/delivery'),
                  ('GET','/v1/code/sessions/session_example/worker/events/stream'),
                  ('POST','/v1/code/sessions/session_example/worker/heartbeat'),
                  ('POST','/v1/code/sessions/session_example/client/presence'),
                  ('POST','/v1/sessions/session_example/archive')]
        for method,path in routes:
            self.assertTrue(decision('api.anthropic.com',method,path,provider='claude-remote')[0],path)
            self.assertFalse(decision('api.anthropic.com',method,path,provider='claude')[0],path)
    def test_remote_telemetry_unknown_deny(self):
        for host,method,path in [('api.anthropic.com','POST','/api/event_logging/v2/batch'),('api.anthropic.com','POST','/api/claude_code/metrics'),('api.anthropic.com','POST','/v1/code/sessions/id/worker/telemetry'),('api.anthropic.com','GET','/v1/code/sessions/id/worker/unknown'),('api.anthropic.com','POST','/v1/code/sessions/id/worker/events/extra'),('api.anthropic.com','GET','/v1/code/sessions/id%2Fworker/events/stream'),('api.openai.com','POST','/v1/responses')]:
            self.assertFalse(decision(host,method,path,provider='claude-remote')[0],path)
    def test_normal_model(self):
        self.assertTrue(decision('api.anthropic.com','POST','/v1/messages',provider='claude-remote')[0])
