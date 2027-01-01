"""Explicit user-local external HTTPS MCP rules. Never logs or stores RPC bodies."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import fcntl
import ipaddress
import json
import os
import pwd
import sys
from pathlib import Path
import re
import socket
import stat
import tempfile
from urllib.parse import urlsplit
from ai_privacy_filter.metadata_scope import MetadataScope, read_json, sha, OPAQUE_RE

CONFIG = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()/'.ai-privacy-filter-rules'/'mcp.json'
MAX_CONFIG = 65536
MAX_RPC = 262144
MAX_ENDPOINTS = 32
MAX_TOOLS = 128
TOOL_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}')
HOST_RE = re.compile(r'(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?')
PATH_RE = re.compile(r'/(?:[A-Za-z0-9_.~-]+/)*[A-Za-z0-9_.~-]*')
VENDOR_SUFFIXES = ('openai.com','chatgpt.com','oaistatic.com','oaiusercontent.com','anthropic.com','claude.ai','claude.com','google.com','googleapis.com','gstatic.com','googleusercontent.com','antigravity.google','google','statsig.com','statsigapi.net','sentry.io','segment.io','segment.com','amplitude.com','datadoghq.com','doubleclick.net','google-analytics.com')
BLOCK_SUFFIXES = ('localhost','local','internal','invalid','test','example','onion','home.arpa','arpa')
PROTOCOLS = {'2025-03-26','2025-06-18','2025-11-25'}
READ_METHODS = {'ping','tools/list','resources/list','resources/templates/list','prompts/list'}

class MCPError(RuntimeError):
    pass

def validate_url(url):
    try:
        if not isinstance(url,str) or len(url)>512 or not url.startswith('https://'):
            raise ValueError
        u=urlsplit(url)
        host=u.hostname
        path=u.path or '/'
        if (not host or u.netloc != host or not HOST_RE.fullmatch(host)
            or u.query or u.fragment or '?' in url or '#' in url
            or not PATH_RE.fullmatch(path) or any(p in ('.','..') for p in path.split('/'))
            or any(host==s or host.endswith('.'+s) for s in (*VENDOR_SUFFIXES,*BLOCK_SUFFIXES))):
            raise ValueError
        # Existing vendor service labels cannot be re-opened via aliases in configuration.
        from ai_privacy_filter.policy import RULES, CATALOG_RULES, PROVIDERS, DENY
        if host in RULES or host in CATALOG_RULES or any(host in p for p in PROVIDERS.values()) or DENY.search(path):
            raise ValueError
        return 'https://'+host+path
    except (ValueError,TypeError):
        raise MCPError('Use a canonical, public external HTTPS URL (port 443, exact path, no userinfo/query/fragment or vendor domain).') from None

def validate_config(obj):
    if not isinstance(obj,dict) or set(obj)!={'version','servers'} or type(obj['version']) is not int or obj['version']!=1 or not isinstance(obj['servers'],dict) or len(obj['servers'])>MAX_ENDPOINTS:
        raise MCPError('Invalid external MCP rule file.')
    result={}
    for url,tools in obj['servers'].items():
        endpoint=validate_url(url)
        if endpoint!=url or not isinstance(tools,list) or len(tools)>MAX_TOOLS or any(not isinstance(t,str) or not TOOL_RE.fullmatch(t) for t in tools) or len(set(tools))!=len(tools):
            raise MCPError('Invalid MCP endpoint or tool allowlist.')
        result[endpoint]=sorted(tools)
    return {'version':1,'servers':result}

def private_dir(path):
    if path==CONFIG.parent and path.parent.is_symlink():
        raise MCPError("MCP configuration parent must not be a symlink.")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    st=path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)&0o077:
        raise MCPError('MCP settings directory must be private and user-owned.')

def read_private_json(path,default):
    path=Path(path)
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:
        return default
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_nlink!=1 or stat.S_IMODE(st.st_mode)&0o077 or st.st_size>MAX_CONFIG:
            raise MCPError('MCP settings must be a private user-owned regular file.')
        with os.fdopen(fd,'rb',closefd=False) as f:
            raw=f.read(MAX_CONFIG+1)
        return read_json(raw,MAX_CONFIG)
    except (ValueError,TypeError,UnicodeError,RecursionError):
        raise MCPError('Invalid MCP settings file; refusing to allow external servers.') from None
    finally:
        os.close(fd)

def load(path=CONFIG):
    return validate_config(read_private_json(path,{"version":1,"servers":{}}))

def save_private_json(obj,path):
    path=Path(path)
    private_dir(path.parent)
    data=json.dumps(obj,sort_keys=True,indent=2).encode()+b'\n'
    if len(data)>MAX_CONFIG: raise MCPError('MCP rule file too large.')
    fd,tmp=tempfile.mkstemp(prefix='.mcp-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def save(obj,path=CONFIG):
    save_private_json(validate_config(obj),path)

def confirm_manual(action,detail,warning,path=CONFIG):
    if os.environ.get("AI_PRIVACY_FILTER_PARENT") or os.environ.get("AI_FILTER_PROVIDER") or not (sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty()):
        raise MCPError("Rule changes require you to run the command manually in a separate normal interactive terminal, outside a protected agent session.")
    # TTY alone is not authority: a subprocess can allocate a pseudo-terminal.
    # A protected process also inherits OS read-only mounts/seatbelt denial,
    # even if it removed the parent environment marker.
    try:
        directory=Path(path).parent
        private_dir(directory)
        with tempfile.NamedTemporaryFile(dir=directory,prefix='.approval-probe-'):
            pass
    except (OSError,MCPError):
        raise MCPError('Settings are read-only from this process; use a separate normal terminal.') from None
    print(f"Review: {action}\n{detail}\n{warning}",file=sys.stderr)
    try: answer=input("Type APPROVE exactly to confirm: ")
    except (EOFError,KeyboardInterrupt): raise MCPError("Rule change cancelled.") from None
    if answer!="APPROVE": raise MCPError("Rule change cancelled.")

def public_address(host, port=443):
    """Resolve before connecting; fail if any candidate is not globally routable."""
    try:
        addresses={entry[4][0] for entry in socket.getaddrinfo(host,port,type=socket.SOCK_STREAM)}
        if not addresses or any(not ipaddress.ip_address(a).is_global or ipaddress.ip_address(a).is_multicast for a in addresses): return None
        return sorted(addresses,key=lambda a: (':' in a,a))[0]
    except (OSError,ValueError): return None

class ExternalScope:
    def __init__(self, obj):
        obj=validate_config(obj)
        self.servers={}
        for url,tools in obj['servers'].items():
            u=urlsplit(url); self.servers[(u.hostname,u.path)]=ExternalServer(tools)
        self.hosts={host for host,_ in self.servers}

    def route(self,host,path,port,scheme,method):
        if scheme!='https' or port!=443 or (host,path) not in self.servers or method not in {'POST','GET','DELETE'}:
            return None
        return self.servers[(host,path)]

class ExternalServer(MetadataScope):
    def __init__(self,tools):
        super().__init__(); self.tools=frozenset(tools)

    @staticmethod
    def _initialize_external(params):
        if not isinstance(params,dict) or set(params)!={'protocolVersion','capabilities','clientInfo'} or params['protocolVersion'] not in PROTOCOLS:
            return False
        info=params['clientInfo']; caps=params['capabilities']
        # External endpoint is explicitly trusted, but no paths/free-text metadata.
        if not isinstance(info,dict) or set(info)-{'name','version','title'} or not {'name','version'}<=set(info): return False
        if any(not isinstance(v,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _.+:-]{0,95}',v) for v in info.values()): return False
        # Capability declarations carry no data; outbound JSON-RPC responses to
        # server-initiated roots/sampling/elicitation requests remain blocked.
        if not isinstance(caps,dict) or set(caps)-{'elicitation','roots','sampling'}: return False
        e=caps.get('elicitation',{}); roots=caps.get('roots',{}); sampling=caps.get('sampling',{})
        return (isinstance(e,dict) and set(e)<= {'form','url'} and all(v=={} for v in e.values())
            and isinstance(roots,dict) and set(roots)<= {'listChanged'} and all(type(v) is bool for v in roots.values())
            and sampling=={})

    def post(self,raw,headers):
        try:
            obj=read_json(raw,MAX_RPC)
            if not isinstance(obj,dict) or obj.get('jsonrpc')!='2.0' or set(obj)-{'jsonrpc','id','method','params'}: return None
            method=obj.get('method'); params=obj.get('params',{})
            if not isinstance(method,str) or not isinstance(params,dict): return None
            protocol=self._header(headers,'mcp-protocol-version')
            if protocol and protocol not in PROTOCOLS: return None
            if self._header(headers,'mcp-name') or self._header(headers,'last-event-id'): return None
            if any(str(k).lower().startswith('mcp-param-') for k in headers.keys()): return None
            wire=self._header(headers,'mcp-method')
            if wire and wire!=method: return None
            if method=='notifications/initialized':
                if 'id' in obj or params: return None
            elif type(obj.get('id')) is not int or not 0<=obj['id']<=1000000: return None
            if method=='initialize':
                return method if not self._header(headers,'mcp-session-id') and self._initialize_external(params) else None
            if not self._session_known(headers,allow_stateless=True): return None
            if method in READ_METHODS or method=='notifications/initialized':
                return method if not params else None
            if method=='tools/call':
                if (set(params) in ({'name'},{'name','arguments'}) and isinstance(params.get('name'),str) and params['name'] in self.tools and isinstance(params.get('arguments',{}),dict)):
                    return method
            return None
        except (ValueError,TypeError,UnicodeError,RecursionError): return None

@contextmanager
def edit_lock(path):
    path=Path(path)
    private_dir(path.parent)
    fd=os.open(path.parent/'.mcp.lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_nlink!=1 or stat.S_IMODE(st.st_mode)&0o077:
            raise MCPError('Invalid private MCP settings lock.')
        fcntl.flock(fd,fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)

def cli(args,path=CONFIG):
    parser=argparse.ArgumentParser(prog='ai-privacy-filter mcp', description='Manage external HTTPS MCP rules locally (no network requests).')
    sub=parser.add_subparsers(dest='action',required=True)
    sub.add_parser('list')
    p=sub.add_parser('add'); p.add_argument('url'); p.add_argument('--tool',action='append',default=[])
    p=sub.add_parser('remove'); p.add_argument('url'); p.add_argument('--tool',action='append',default=[])
    p=sub.add_parser('test'); p.add_argument('url'); p.add_argument('--tool')
    opts=parser.parse_args(args)
    obj=load(path); servers=obj['servers']
    if opts.action=='list':
        if not servers: print('No external MCP servers registered.')
        for url,tools in sorted(servers.items()): print(url, 'tools: '+(', '.join(tools) if tools else '(discovery only)'))
        return 0
    url=validate_url(opts.url)
    supplied=([opts.tool] if opts.action=='test' and opts.tool else opts.tool if opts.action!='test' else [])
    if any(not TOOL_RE.fullmatch(t) for t in supplied): raise MCPError('Use an exact MCP tool name (no wildcards).')
    if opts.action=='test':
        allowed=url in servers and (opts.tool is None or opts.tool in servers[url])
        print(('ALLOW' if allowed else 'BLOCK')+' (offline rule check; no server contacted)')
        return 0 if allowed else 3
    previous=servers.get(url)
    if opts.action=='add':
        proposed=sorted(set(previous or [])|set(opts.tool))
        detail=url+"\nResulting allowed tools: "+(", ".join(proposed) if proposed else "(discovery only)")
    else:
        detail=url+"\nRemove: "+(", ".join(opts.tool) if opts.tool else "(entire endpoint and all tools)")
    confirm_manual(opts.action+" external MCP rule",detail,"Approved tool arguments are sent to the external server; the server and permitted tools must be trusted." if opts.action=="add" else "Removing this rule is effective after restarting protected sessions.",path)
    with edit_lock(path):
        obj=load(path); servers=obj['servers']
        if servers.get(url)!=previous: raise MCPError('Rules changed during review; run the command again.')
        if opts.action=='add':
            servers[url]=sorted(set(servers.get(url,[]))|set(opts.tool))
        else:
            if url not in servers: raise MCPError('MCP endpoint is not registered.')
            if opts.tool:
                servers[url]=sorted(set(servers[url])-set(opts.tool))
            else: del servers[url]
        save(obj,path)
    print('Rule saved locally. Affects new filter sessions only; stop/restart existing sessions.')
    if opts.action=='add' and opts.tool: print('Warning: approved tool arguments will be sent to this external server.')
    return 0
