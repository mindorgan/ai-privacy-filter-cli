"""Explicit exact HTTPS route overrides, user-local and snapshotted per session."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlsplit
from ai_privacy_filter.external_mcp import (CONFIG, HOST_RE, PATH_RE, BLOCK_SUFFIXES, MCPError, MAX_CONFIG,
                          private_dir, edit_lock, read_json, confirm_manual, read_private_json)

ROUTE_CONFIG=CONFIG.parent/'routes.json'
METHODS={'GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS'}
MAX_ROUTES=64
MAX_BODY=1024*1024

def validate_route(method,url):
    if not isinstance(method,str) or method not in METHODS:
        raise MCPError('Use one exact HTTP method (GET, POST, PUT, PATCH, DELETE, HEAD or OPTIONS).')
    try:
        if not isinstance(url,str) or len(url)>512 or not url.startswith('https://'): raise ValueError
        u=urlsplit(url); host=u.hostname; path=u.path or '/'
        if (not host or u.netloc!=host or not HOST_RE.fullmatch(host) or '?' in url or '#' in url
            or not PATH_RE.fullmatch(path) or any(p in ('.','..') for p in path.split('/'))
            or any(host==s or host.endswith('.'+s) for s in BLOCK_SUFFIXES)): raise ValueError
        return method,'https://'+host+path
    except (ValueError,TypeError):
        raise MCPError('Use one public canonical HTTPS URL (443, exact path; no userinfo, query, fragment, IP, or wildcard).') from None

def validate_config(obj):
    if not isinstance(obj,dict) or set(obj)!={'version','routes'} or type(obj['version']) is not int or obj['version']!=1 or not isinstance(obj['routes'],list) or len(obj['routes'])>MAX_ROUTES:
        raise MCPError('Invalid exact route rule file.')
    out=[]
    for r in obj['routes']:
        if not isinstance(r,dict) or set(r)!={'method','url','allow_query'} or type(r['allow_query']) is not bool: raise MCPError('Invalid exact route rule.')
        m,u=validate_route(r['method'],r['url'])
        if u!=r['url'] or any(x[:2]==(m,u) for x in out): raise MCPError('Invalid or duplicate exact route.')
        out.append((m,u,r['allow_query']))
    return {'version':1,'routes':[{'method':m,'url':u,'allow_query':q} for m,u,q in sorted(out)]}

def load(path=ROUTE_CONFIG):
    return validate_config(read_private_json(path,{'version':1,'routes':[]}))

def save(obj,path=ROUTE_CONFIG):
    from ai_privacy_filter.external_mcp import save_private_json
    save_private_json(validate_config(obj),path)

class RouteScope:
    def __init__(self,obj):
        self.routes={}
        for r in validate_config(obj)['routes']:
            u=urlsplit(r['url']); self.routes[(u.hostname,u.path,r['method'])]=r['allow_query']
        self.hosts={h for h,p,m in self.routes}
    def allowed(self,host,path,port,scheme,method):
        p,sep,query=path.partition('?')
        key=(host,p,method)
        return (port==443 and scheme=='https' and key in self.routes and (not sep or (self.routes[key] and 0<len(query)<=4096 and all(32<=ord(c)<=126 for c in query) and '#' not in query)))

def cli(args,path=ROUTE_CONFIG):
    parser=argparse.ArgumentParser(prog='ai-privacy-filter route',description='Manage explicit exact HTTPS route overrides (no network requests).')
    sub=parser.add_subparsers(dest='action',required=True); sub.add_parser('list')
    for name in ('add','remove','test'):
        p=sub.add_parser(name);p.add_argument('method');p.add_argument('url')
        if name in ('add','test'): p.add_argument('--allow-query',action='store_true')
    opts=parser.parse_args(args)
    obj=load(path)
    if opts.action=='list':
        for r in obj['routes']: print(r['method'],r['url'],'(arbitrary query permitted)' if r['allow_query'] else '')
        if not obj['routes']: print('No explicit route overrides.')
        return 0
    method,url=validate_route(opts.method.upper(),opts.url)
    rule={'method':method,'url':url,'allow_query':getattr(opts,'allow_query',False)}
    def match(r): return r['method']==method and r['url']==url
    if opts.action=='test':
        allowed=any(match(r) and (not opts.allow_query or r['allow_query']) for r in obj['routes']); print(('ALLOW' if allowed else 'BLOCK')+' (offline exact override check)');return 0 if allowed else 3
    warning=('WARNING: this override bypasses the normal filter for exactly this request route, including vendor telemetry. '
             'Headers and up to 1 MiB of arbitrary body data may be sent. Prefer narrow MCP tool rules. '
             'Do not allow sensitive routes unless you understand what data can leave your computer.')
    if rule['allow_query']: warning+=' ANY query parameters on this exact path may also carry arbitrary data or credentials.'
    confirm_manual(opts.action+' exact route',method+' '+url+(' (ANY QUERY permitted)' if rule['allow_query'] else ' (no query)' if opts.action=='add' else ''),warning if opts.action=='add' else 'Removing this exception restores normal policy.',path)
    with edit_lock(path):
        obj=load(path); rules=obj['routes']
        if opts.action=='add':
            rules[:]=[r for r in rules if not match(r)]; rules.append(rule)
        elif any(match(r) for r in rules): rules[:]=[r for r in rules if not match(r)]
        else: raise MCPError('Route override is not registered.')
        save(obj,path)
    print('Rule saved locally. Restart all existing protected sessions for changes to take effect.')
    return 0
