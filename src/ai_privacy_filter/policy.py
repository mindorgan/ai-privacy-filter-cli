"""Fail-closed URL policy. No payload, query, or credential logging."""
from __future__ import annotations
import re
from urllib.parse import parse_qsl, urlsplit
from ai_privacy_filter.metadata_scope import BATCH_PATH, DIRECTORY_PATHS, MCP_PATH

# Exact hostname, methods, full path regex. No domain-wide or API-wide allow.
RULES = {}
def rule(host, methods, pattern):
    RULES.setdefault(host, []).append((frozenset(methods.split()), re.compile(pattern)))

# Discovery/catalog routes are intentionally separate: exact path + GET +
# explicitly bounded query schema. The proxy independently rejects request
# bodies and protocol upgrades for these read-only routes.
CATALOG_RULES = {}
def catalog_rule(host, pattern, query_fields=None):
    CATALOG_RULES.setdefault(host, []).append((
        re.compile(pattern),
        {name: re.compile(regex) for name, regex in (query_fields or {}).items()},
    ))

def catalog_match(host, path):
    for pattern, fields in CATALOG_RULES.get(host, ()):
        if pattern.fullmatch(path):
            return fields
    return None

def catalog_query_allowed(query, fields):
    if not query:
        return True
    if not fields or len(query) > 512 or any(ord(c)<32 or ord(c)>126 for c in query):
        return False
    try:
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True,
                          encoding='utf-8', errors='strict', max_num_fields=len(fields))
    except (ValueError, UnicodeError):
        return False
    seen = set()
    for key, value in pairs:
        if key in seen or key not in fields or not fields[key].fullmatch(value):
            return False
        seen.add(key)
    return True

idp = r'[A-Za-z0-9_-]{1,160}'
uuid = r'[0-9a-fA-F-]{36}'
for host in ('api.openai.com',):
    rule(host, 'POST', r'/v1/(?:responses|chat/completions|completions|embeddings|moderations|audio/(?:speech|transcriptions|translations)|images/(?:generations|edits))')
    rule(host, 'GET', rf'/v1/(?:models(?:/{idp})?|responses/{idp})')
    rule(host, 'POST', rf'/v1/responses/{idp}/cancel')
for host in ('chatgpt.com','chat.openai.com'):
    rule(host, 'GET POST', r'/backend-api/codex/responses')
    rule(host, 'GET', rf'/backend-api/(?:models|me|settings/user|accounts/check(?:/v[1-9])?|codex/models|codex/usage|wham/usage|wham/accounts/check(?:/v[1-9])?|wham/settings/user|wham/models)')
    # Managed workspace policy retrieval, not telemetry or remote sessions.
    rule(host, 'GET', r'/backend-api/wham/config/(?:requirements|bundle)')
    rule(host, 'GET', r'/api/auth/(?:session|providers|csrf)')
    rule(host, 'GET POST', r'/api/auth/(?:signin|callback)(?:/[A-Za-z0-9_-]+)?')
for host in ('auth.openai.com','auth0.openai.com'):
    rule(host, 'GET POST', r'/(?:authorize|oauth/token|oauth/authorize|u/login|u/signup|login|api/accounts/authorize|api/accounts/login)')
for host in ('api.anthropic.com',):
    rule(host, 'POST', r'/v1/(?:messages(?:/count_tokens)?|complete)')
    rule(host, 'GET', rf'/v1/models(?:/{idp})?')
    rule(host, 'POST', r'/v1/oauth/token')
    rule(host, 'GET', r'/api/oauth/(?:profile|usage|validate|claude_cli/roles)')
    # Organization-managed security/permission settings must work in local mode too.
    rule(host, 'GET', r'/api/claude_code/(?:settings|policy_limits)')
for host in ('claude.ai','www.claude.ai'):
    rule(host, 'GET', r'/api/(?:account|account_profile|organizations|bootstrap(?:/[^/]+)?|oauth/usage)')
    rule(host, 'GET POST', r'/oauth/(?:authorize|token|claude-code-client-metadata)')
for host in ('platform.claude.com','console.anthropic.com'):
    rule(host, 'GET POST', r'/(?:oauth/authorize|oauth/token|oauth/code/callback|oauth/code/success|v1/oauth/token)')
for host in ('generativelanguage.googleapis.com',):
    rule(host, 'GET', rf'/v1(?:beta|alpha)?/models(?:/{idp})?')
    rule(host, 'POST', rf'/v1(?:beta|alpha)?/models/{idp}:(?:generateContent|streamGenerateContent|countTokens|embedContent|batchEmbedContents)')
    rule(host, 'GET POST', r'/ws/google\.ai\.generativelanguage\.v1(?:beta|alpha)?\.GenerativeService\.BidiGenerateContent')
for host in ('aiplatform.googleapis.com','us-central1-aiplatform.googleapis.com'):
    rule(host, 'POST', rf'/v1(?:beta1)?/projects/{idp}/locations/{idp}/publishers/google/models/{idp}:(?:generateContent|streamGenerateContent|countTokens|predict)')
for host in ('cloudcode-pa.googleapis.com','daily-cloudcode-pa.googleapis.com','aicode.googleapis.com','businessaicode.googleapis.com'):
    rule(host, 'POST', r'/v1(?:internal|alpha|beta)?:(?:generateContent|streamGenerateContent|countTokens|loadCodeAssist|onboardUser|retrieveUserQuota|fetchAvailableModels|fetchUserInfo)')
rule('accounts.google.com','GET POST',r'/(?:o/oauth2/(?:auth|v2/auth)|signin/oauth(?:/consent)?)')
rule('oauth2.googleapis.com','POST',r'/token')
rule('www.googleapis.com','GET',r'/oauth2/v[23]/(?:userinfo|tokeninfo)')
rule('antigravity.google','GET',r'/(?:auth-success|oauth-callback|oauth/client-metadata\.json)')
# Reviewed vendor-owned discovery endpoints only. No MCP RPC, artifacts,
# package downloads, arbitrary search text, or cloud session registration.
# First-run connectivity checks observed with Claude Code 2.1.358 on WSL2.
# Reuse bodyless, query-free GET validation; no broader auth or telemetry exception.
catalog_rule('api.anthropic.com', r'/api/hello')
catalog_rule('platform.claude.com', r'/v1/oauth/hello')
org_uuid = r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'
catalog_rule('api.anthropic.com', rf'/api/oauth/organizations/{org_uuid}/plugins/list-plugins', {
    'enabled_only': r'true',
    'compact': r'true|false',
    'installation_preference': r'required',
    'wrapped_skills_as_plugins': r'true',
    'include_component_details': r'true',
    'include_hooks': r'true',
    'include_plugin_json_names': r'true',
    'included_default_marketplaces': r'claude-tag-plugins',
})
catalog_rule('api.anthropic.com', rf'/api/oauth/organizations/{org_uuid}/skills/list-skills',
             {'include_wiggle_skills': r'true'})
catalog_rule('api.anthropic.com', rf'/api/oauth/organizations/{org_uuid}/marketplaces')
catalog_rule('api.anthropic.com', r'/api/directory/server-urls')
catalog_rule('api.anthropic.com', r'/v1/mcp_servers', {'limit': r'1000', 'include_additional_installs': r'true'})
catalog_rule('chatgpt.com', r'/backend-api/ps/plugins/installed', {
    'limit': r'200', 'scope': r'GLOBAL|USER|WORKSPACE', 'includeDisplayAssets': r'false',
})
catalog_rule('chatgpt.com', r'/backend-api/ps/plugins/suggested/codex', {
    'scope': r'GLOBAL', 'includeInstalled': r'false',
})
catalog_rule('chatgpt.com', r'/backend-api/ps/plugins/list', {
    'scope': r'GLOBAL|USER|WORKSPACE', 'limit': r'200',
})
catalog_rule('chatgpt.com', r'/backend-api/ps/plugins/workspace/shared', {'limit': r'200'})
# Directory pagination accepts only tokens learned from actual server responses
# (validated in the proxy state, not merely by this syntactic rule).
for directory_path in DIRECTORY_PATHS:
    catalog_rule('chatgpt.com', re.escape(directory_path),
                 {'external_logos': r'true', 'token': r'[!-~]{1,384}'})

# Static Google marketplace JSON URLs confirmed in the official CLI binary.
catalog_rule('www.gstatic.com', r'/antigravity/plugins/marketplace\.json')
catalog_rule('www.gstatic.com', r'/antigravity/plugins-partners/marketplace\.json')

# Known explicit telemetry routes on shared service hosts. Always override.
DENY = re.compile(r'(?:^|/|:)(?:analytics(?:[-_]events)?|telemetry|event[-_]logging|metrics|log_event|logevent|recordcodeassistmetrics|sendtelemetry|reporttelemetry|rum|crash(?:reports?)?|statsig|sentry|tracking|funnel-events)(?:$|/|:|[?_-])', re.I)
PROVIDERS = {
    'claude': {'api.anthropic.com','claude.ai','www.claude.ai','platform.claude.com','console.anthropic.com'},
    'antigravity': {'cloudcode-pa.googleapis.com','daily-cloudcode-pa.googleapis.com','aicode.googleapis.com','businessaicode.googleapis.com','aiplatform.googleapis.com','us-central1-aiplatform.googleapis.com','generativelanguage.googleapis.com','accounts.google.com','oauth2.googleapis.com','www.googleapis.com','antigravity.google','www.gstatic.com'},
    'chatgpt': {'api.openai.com','chatgpt.com','chat.openai.com','auth.openai.com','auth0.openai.com'},
}
# Remote Control is opt-in, never part of the ordinary Claude allowlist.
# Feature evaluation and organization policy are required for eligibility.
CLAUDE_REMOTE_RULES = {
    'api.anthropic.com': [
        (frozenset({'POST'}), re.compile(r'/api/eval(?:-authed)?')),
        (frozenset({'POST'}), re.compile(r'/v1/code/sessions')),
        (frozenset({'POST'}), re.compile(rf'/v1/code/sessions/{idp}/bridge')),
        (frozenset({'POST'}), re.compile(rf'/v1/sessions/{idp}/archive')),
        (frozenset({'GET','PUT'}), re.compile(rf'/v1/code/sessions/{idp}/worker')),
        (frozenset({'GET'}), re.compile(rf'/v1/code/sessions/{idp}/worker/events/stream')),
        (frozenset({'POST'}), re.compile(rf'/v1/code/sessions/{idp}/(?:worker/events|worker/events/delivery|worker/heartbeat|client/presence)')),
    ],
}
PROVIDERS['claude-remote'] = set(PROVIDERS['claude'])
# Explicit cross-provider mode permits the same ordinary API routes for all three
# providers, but never the separate Claude Remote Control routes.
PROVIDERS['cross-provider'] = set().union(PROVIDERS['claude'], PROVIDERS['chatgpt'], PROVIDERS['antigravity'])

def host_allowed(host, port=443, provider=None):
    host=host.lower().rstrip('.')
    return port == 443 and (host in RULES or host in CATALOG_RULES) and (provider is None or host in PROVIDERS.get(provider,set()))

def decision(host, method, path, port=443, scheme='https', provider=None):
    """Return (allowed, reason) for a request; path may include a query."""
    if scheme.lower() != 'https' or not host_allowed(host, port, provider):
        return False, 'destination'
    # Reject ambiguous/encoded slashes, dot segments and control characters.
    p, _, query = path.partition('?')
    if not p.startswith('/') or '//' in p or '\\' in p or '%' in p or any(ord(c)<32 or ord(c)==127 for c in p) or any(x in ('.','..') for x in p.split('/')):
        return False, 'ambiguous-path'
    if DENY.search(p):
        return False, 'telemetry'
    normalized_host = host.lower().rstrip('.')
    if normalized_host == 'chatgpt.com' and p == BATCH_PATH:
        # Actual request body must be verified against directory-issued IDs.
        return (True, 'metadata-post') if method.upper() == 'POST' and not query else (False, 'metadata-route')
    if normalized_host == 'chatgpt.com' and p == MCP_PATH:
        # The proxy performs strict bounded JSON-RPC/session validation before
        # forwarding. Tool execution and arbitrary messages are never approved.
        return (True, 'mcp-control') if method.upper() in {'POST','GET','DELETE'} and not query else (False, 'mcp-route')
    catalog = catalog_match(host.lower().rstrip('.'), p)
    if catalog is not None:
        if method.upper() != 'GET':
            return False, 'catalog-method'
        if not catalog_query_allowed(query, catalog):
            return False, 'catalog-query'
        return True, 'catalog-readonly'
    for verbs, regex in RULES.get(host.lower().rstrip('.'), ()):
        if method.upper() in verbs and regex.fullmatch(p):
            return True, 'allowlisted'
    if provider == 'claude-remote':
        for verbs, regex in CLAUDE_REMOTE_RULES.get(host.lower().rstrip('.'), []):
            if method.upper() in verbs and regex.fullmatch(p):
                return True, 'remote-control-allowlisted'
    return False, 'unlisted-route'

if __name__ == '__main__':
    import sys
    if len(sys.argv) != 3:
        print('Usage: python3 policy.py METHOD HTTPS_URL')
        raise SystemExit(2)
    try:
        u=urlsplit(sys.argv[2])
        ok, why=decision(u.hostname or '',sys.argv[1],(u.path or '/') + ('?' + u.query if u.query else ''),u.port or 443,u.scheme)
        if ok and why in ('metadata-post','mcp-control'):
            print('REQUIRES_BODY_OR_SESSION_VALIDATION',why)
            raise SystemExit(3)
        print(('ALLOW' if ok else 'BLOCK'),why)
        raise SystemExit(0 if ok else 3)
    except ValueError:
        print('BLOCK invalid URL'); raise SystemExit(3)
