"""Strict, ephemeral verification for vendor-owned read-only connector discovery.

Never stores or logs request bodies, tool arguments, raw cursor/session IDs, or
directory results. Hashes are held only in the current proxy process.
"""
from __future__ import annotations
import hashlib
import json
import re
from urllib.parse import parse_qs

DIRECTORY_PATHS = frozenset({
    '/backend-api/connectors/directory/list',
    '/backend-api/connectors/directory/list_workspace',
})
BATCH_PATH = '/backend-api/ps/apps/batch'
MCP_PATH = '/backend-api/ps/mcp'
MAX_POST = 16384
MAX_DIRECTORY_RESPONSE = 2 * 1024 * 1024
ID_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}')
OPAQUE_RE = re.compile(r'[\x21-\x7e]{1,384}')
MODEL_RE = re.compile(r'gpt-[0-9]{1,2}(?:\.[0-9]{1,2})?(?:-(?:codex|mini|nano|sol|pro|spark|high|low))?')
VERSION_RE = re.compile(r'[0-9]{1,3}\.[0-9]{1,4}\.[0-9]{1,4}')
PROTOCOLS = {'2025-06-18'}
TRANSPORT_PROTOCOLS = {'2025-03-26','2025-06-18','2025-11-25'}
READ_METHODS = {'ping','tools/list','resources/list','resources/templates/list','prompts/list'}
PROTOCOL_HEADERS = ('mcp-name','last-event-id')

def sha(value):
    return hashlib.sha256(value.encode('utf-8')).digest()

def reject_duplicate(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key]=value
    return result

def reject_constant(_value):
    raise ValueError('invalid JSON constant')

def read_json(raw, limit):
    if not isinstance(raw, bytes) or not raw or len(raw)>limit:
        raise ValueError('invalid JSON size')
    return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=reject_duplicate,parse_constant=reject_constant)

class MetadataScope:
    def __init__(self):
        self.app_ids=set()
        self.tokens={path:set() for path in DIRECTORY_PATHS}
        self.mcp_ids=set()
        self.mcp_stateless=False

    def directory_allowed(self, path):
        route,_,query=path.partition('?')
        if route not in DIRECTORY_PATHS: return True
        params=parse_qs(query,keep_blank_values=True)
        if 'token' not in params: return True
        return len(params['token'])==1 and sha(params['token'][0]) in self.tokens[route]

    def learn_directory(self, path, raw):
        route=path.partition('?')[0]
        if route not in DIRECTORY_PATHS: return
        try:
            obj=read_json(raw, MAX_DIRECTORY_RESPONSE)
            if not isinstance(obj,dict) or not isinstance(obj.get('apps'),list): return
            # Only IDs from the official directory's actual response.
            for item in obj['apps'][:4096]:
                if len(self.app_ids)>=4096: break
                value=item.get('id') if isinstance(item,dict) else None
                if isinstance(value,str) and ID_RE.fullmatch(value):
                    self.app_ids.add(sha(value))
            token=obj.get('nextToken',obj.get('next_token'))
            if isinstance(token,str) and OPAQUE_RE.fullmatch(token) and len(self.tokens[route])<64:
                self.tokens[route].add(sha(token))
        except (ValueError,TypeError,UnicodeError,RecursionError):
            return

    def batch_allowed(self, raw):
        try:
            obj=read_json(raw,MAX_POST)
            if (not isinstance(obj,dict) or set(obj)!={'app_ids','include_tools'}
                    or type(obj['include_tools']) is not bool
                    or not isinstance(obj['app_ids'],list)
                    or not 1<=len(obj['app_ids'])<=200):
                return False
            values=obj['app_ids']
            return (all(isinstance(v,str) and ID_RE.fullmatch(v) and sha(v) in self.app_ids for v in values)
                    and len(set(values))==len(values))
        except (ValueError,TypeError,UnicodeError,RecursionError):
            return False

    @staticmethod
    def _header(headers,name):
        return headers.get(name,'')

    def _session_known(self, headers, *, allow_stateless=False):
        session=self._header(headers,'mcp-session-id')
        if session:
            return bool(OPAQUE_RE.fullmatch(session) and sha(session) in self.mcp_ids)
        return allow_stateless and self.mcp_stateless

    def mcp_http_allowed(self, method, headers):
        # Bodyless server stream or cleanup only for session ID returned
        # by this same proxy's successful initialize response.
        if method not in ('GET','DELETE'): return False
        protocol=self._header(headers,'mcp-protocol-version')
        if protocol and protocol not in TRANSPORT_PROTOCOLS: return False
        if any(self._header(headers,k) for k in (*PROTOCOL_HEADERS,'mcp-method')):
            return False
        if any(str(k).lower().startswith('mcp-param-') for k in headers.keys()): return False
        return self._session_known(headers)

    @staticmethod
    def _initialize(params):
        if not isinstance(params,dict) or set(params)!={'protocolVersion','capabilities','clientInfo'}:
            return False
        if params['protocolVersion'] not in PROTOCOLS: return False
        info=params['clientInfo']
        if (not isinstance(info,dict) or set(info) not in ({'name','version'},{'name','version','title'})
            or info['name']!='codex-mcp-client'
            or not isinstance(info['version'],str) or not VERSION_RE.fullmatch(info['version'])
            or ('title' in info and info['title']!='Codex')):
            return False
        caps=params['capabilities']
        if caps=={}: return True
        if not isinstance(caps,dict) or set(caps)!={'elicitation'}: return False
        elicitation=caps['elicitation']
        return (isinstance(elicitation,dict) and set(elicitation)<= {'form','url'}
                and all(v=={} for v in elicitation.values()))

    @staticmethod
    def _list_params(method, params):
        if params=={}: return True
        if method!='tools/list' or not isinstance(params,dict) or set(params)!={'_meta'}: return False
        meta=params['_meta']
        if not isinstance(meta,dict) or set(meta)!={'x-codex-turn-metadata'}: return False
        model=meta['x-codex-turn-metadata']
        return (isinstance(model,dict) and set(model)=={'model'} and isinstance(model['model'],str)
                and MODEL_RE.fullmatch(model['model']) is not None)

    def mcp_post_method(self, raw, headers):
        """Return method iff an exact bounded metadata-only RPC is allowed."""
        try:
            obj=read_json(raw,MAX_POST)
            if (not isinstance(obj,dict) or obj.get('jsonrpc')!='2.0'
                or set(obj)-{'jsonrpc','id','method','params'}
                or not isinstance(obj.get('method'),str)): return None
            method=obj['method']
            protocol=self._header(headers,'mcp-protocol-version')
            if protocol and protocol not in TRANSPORT_PROTOCOLS: return None
            if any(self._header(headers,k) for k in PROTOCOL_HEADERS): return None
            if any(str(k).lower().startswith('mcp-param-') for k in headers.keys()): return None
            wire_method=self._header(headers,'mcp-method')
            if wire_method and wire_method!=method: return None
            params=obj.get('params',{})
            if method=='notifications/initialized':
                if 'id' in obj or params!={}: return None
            elif type(obj.get('id')) is not int or not 0<=obj['id']<=1000000:
                return None
            if method=='initialize':
                return method if not self._header(headers,'mcp-session-id') and self._initialize(params) else None
            if not self._session_known(headers,allow_stateless=True): return None
            if method in READ_METHODS and self._list_params(method,params): return method
            if method=='notifications/initialized': return method
            return None
        except (ValueError,TypeError,UnicodeError,RecursionError):
            return None

    def learn_mcp_init(self, headers):
        session=self._header(headers,'mcp-session-id')
        if not session:
            self.mcp_stateless=True
        elif OPAQUE_RE.fullmatch(session) and len(self.mcp_ids)<32:
            self.mcp_ids.add(sha(session))

    def forget_mcp(self, headers):
        session=self._header(headers,'mcp-session-id')
        if session: self.mcp_ids.discard(sha(session))
