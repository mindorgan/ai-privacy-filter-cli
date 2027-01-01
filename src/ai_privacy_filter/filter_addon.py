"""Explicit proxy addon; no traffic contents saved. Only bind localhost."""
from pathlib import Path
import sys
import os
import re
import json
import fcntl
import stat
from datetime import datetime, timezone
from ai_privacy_filter.policy import host_allowed, decision
from ai_privacy_filter.metadata_scope import MetadataScope, DIRECTORY_PATHS, MCP_PATH, MAX_POST, MAX_DIRECTORY_RESPONSE
from ai_privacy_filter.external_mcp import ExternalScope, load as load_external_rules, MAX_RPC, public_address
from ai_privacy_filter.route_exceptions import load as load_route_rules, RouteScope, MAX_BODY
from mitmproxy import http
from collections import Counter

class ConcurrentBlockLog:
    """Serialize all writers, including rollover, with an adjacent flock.

    Each write opens the current filename inside the lock. No process holds
    a stale handle to an archive after another process rotates it.
    """
    def __init__(self, path, max_bytes=1024*1024, backup_count=3):
        self.path = Path(path)
        self.max_bytes = max_bytes
        self.backup_count = backup_count
        self.lock_path = self.path.with_name(self.path.name + '.lock')
        if max_bytes < 1 or backup_count < 1:
            raise ValueError('invalid audit log retention')
        self.path.parent.mkdir(mode=0o700, exist_ok=True)
        self._validate_directory()

    def _validate_directory(self):
        st = self.path.parent.lstat()
        if (not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid()
                or stat.S_IMODE(st.st_mode) & 0o077):
            raise OSError('audit directory must be private and user-owned')

    @staticmethod
    def _validate_stat(st):
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1:
            raise OSError('audit entry must be a user-owned regular file')

    @classmethod
    def _private_open(cls, path, flags):
        fd = os.open(path, flags | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            cls._validate_stat(os.fstat(fd))
            os.fchmod(fd, 0o600)
            return fd
        except BaseException:
            os.close(fd)
            raise

    def _archive(self, n):
        return self.path.with_name(f'{self.path.name}.{n}')

    def _rotate(self):
        # Reject unsafe/symlink archives, and keep existing archives private.
        # The process-wide lock is held until the new record is appended.
        for n in range(self.backup_count + 1):
            candidate = self._archive(n) if n else self.path
            try:
                st = candidate.lstat()
            except FileNotFoundError:
                continue
            self._validate_stat(st)
            if stat.S_IMODE(st.st_mode) != 0o600:
                fd = self._private_open(candidate, os.O_RDONLY)
                os.close(fd)
        for n in range(self.backup_count - 1, 0, -1):
            try:
                os.replace(self._archive(n), self._archive(n+1))
            except FileNotFoundError:
                pass
        os.replace(self.path, self._archive(1))

    def write(self, record):
        line = (json.dumps(record, ensure_ascii=True, separators=(',',':')) + '\n').encode('ascii')
        if len(line) > self.max_bytes:
            return
        self._validate_directory()
        lock_fd = self._private_open(self.lock_path, os.O_RDWR)
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX)
            fd = self._private_open(self.path, os.O_WRONLY | os.O_APPEND)
            try:
                size = os.fstat(fd).st_size
                if size and size + len(line) > self.max_bytes:
                    os.close(fd)
                    fd = None
                    self._rotate()
                    fd = self._private_open(self.path, os.O_WRONLY | os.O_APPEND)
                    size = 0
                try:
                    view = memoryview(line)
                    while view:
                        count = os.write(fd, view)
                        if count == 0:
                            raise OSError('short audit write')
                        view = view[count:]
                except Exception:
                    # Best-effort rollback of a partial write, still under lock.
                    try:
                        os.ftruncate(fd, size)
                    except OSError:
                        pass
                    raise
            finally:
                if fd is not None:
                    os.close(fd)
        finally:
            # Closing the descriptor releases the flock, including on exceptions.
            os.close(lock_fd)


class Filter:
    def __init__(self):
        self.counts = Counter()
        self.metadata_scope = MetadataScope()
        try:
            snapshot=os.environ.get("AI_FILTER_EXTERNAL_MCP_SNAPSHOT")
            self.external=ExternalScope(load_external_rules(snapshot) if snapshot else {"version":1,"servers":{}})
        except Exception:
            self.external=ExternalScope({"version":1,"servers":{}})
        try:
            snapshot=os.environ.get("AI_FILTER_ROUTE_SNAPSHOT")
            self.routes=RouteScope(load_route_rules(snapshot) if snapshot else {"version":1,"routes":[]})
        except Exception:
            self.routes=RouteScope({"version":1,"routes":[]})
        self.provider=os.environ.get('AI_FILTER_PROVIDER') or None
        self.audit = None
        token = os.environ.get('AI_FILTER_SESSION_ID', '')
        # Only launcher-generated random session tokens; never arbitrary env text.
        self.session = token[:12] if re.fullmatch(r'[a-f0-9]{32}', token) else None
        log_path=os.environ.get('AI_FILTER_BLOCK_LOG')
        if log_path:
            try:
                self.audit = ConcurrentBlockLog(log_path)
            except Exception:
                # An unavailable or unsafe audit destination cannot disable policy.
                pass
    @staticmethod
    def safe_method(method):
        return method if method in {'GET','POST','PUT','PATCH','DELETE','OPTIONS','HEAD','CONNECT','TRACE'} else 'OTHER'

    @staticmethod
    def _tokenlike(part):
        return (
            len(part)>32 or '@' in part or '%' in part
            or not re.fullmatch(r'[a-zA-Z0-9_.:-]*',part)
            or re.search(r'[0-9a-fA-F]{12,}',part)
            or re.match(r'(?i)(?:sdk-|sk[-_]|pk[-_]|gh[pousr]_|github_pat_|xox[baprs]-|ya29\.|bearer[-_]|token[-_]|secret[-_]|key[-_]|password[-_])',part)
            or (len(part)>15 and re.search('[A-Z]',part) and re.search('[a-z]',part) and re.search('[0-9]',part))
            or re.search(r'[A-Z][a-zA-Z0-9_-]{16,}',part)
            or re.fullmatch(r'\d{6,}',part)
        )

    @classmethod
    def safe_host(cls, host):
        host=host[:253]
        if not re.fullmatch(r'[A-Za-z0-9.:-]+',host):
            return '[redacted]'
        # DNS can carry sensitive values in a subdomain label too. Preserve
        # useful destination labels but redact obvious identifiers/credentials.
        return '.'.join('[redacted]' if cls._tokenlike(p) else p for p in host.split('.'))

    @classmethod
    def safe_path(cls,path):
        # Preserve normal endpoint words, redact likely IDs/keys/encoded material.
        path=path.split('?',1)[0].split('#',1)[0]
        safe=[]
        # Redact identifiers following credential/identity-bearing path labels.
        # Since arbitrary strings can encode data, path and host redaction is
        # heuristic. Bodies, headers, query strings and fragments are never read.
        identifier_parents={'tokens','secrets','passwords','keys','sessions','organizations','users','projects','responses'}
        previous = ''
        for part in path.split('/'):
            if cls._tokenlike(part) or (previous.lower() in identifier_parents and part):
                safe.append('[redacted]')
            else:
                safe.append(part)
            previous = part
        return '/'.join(safe)[:300]
    def audit_block(self, flow, reason):
        if not self.audit:return
        try:
            if isinstance(flow,http.HTTPFlow):
                req=flow.request
                host=self.safe_host(req.host)
                path=self.safe_path(req.path) if req.method!='CONNECT' else ''
                method=self.safe_method(req.method)
            else:
                host='';path='';method='TRANSPORT'
            record=dict(time=datetime.now(timezone.utc).isoformat(),method=method,
                        host=host,path=path,reason=reason)
            if self.session is not None:
                record['session']=self.session
            self.audit.write(record)
        except Exception:
            # Logging failure must never turn a blocked request into an allow.
            pass
    def note(self, flow, decision):
        if os.environ.get('AI_FILTER_TEST_DIAGNOSTICS') != '1':
            return
        try:
            req=flow.request
            # Opt-in diagnostics use the same metadata-only sanitization.
            print('TEST', decision, self.safe_method(req.method), self.safe_host(req.host),
                  self.safe_path(req.path) if req.method!='CONNECT' else '', flush=True)
        except Exception:
            pass
    def blocked(self, flow, reason):
        self.counts['blocked:'+reason] += 1
        flow.response = http.Response.make(403, b'Blocked by local AI privacy policy.\n',
                                           {'content-type':'text/plain',
                                            'cache-control':'no-store'})
        self.note(flow, 'blocked:'+reason)
        self.audit_block(flow,reason)
    def http_connect(self, flow):
        try:
            if not (host_allowed(flow.request.host, flow.request.port, self.provider) or (flow.request.port==443 and flow.request.host in (self.external.hosts|self.routes.hosts))):
                self.blocked(flow, 'destination')
        except Exception:
            self.blocked(flow, 'policy-error')
    def server_connect(self, data):
        # Pin one globally routable address; preserve the original TLS SNI.
        host,port=data.server.address or (None,None)
        if host in (self.external.hosts|self.routes.hosts):
            ip=public_address(host,port)
            if ip is None:
                data.server.error="External MCP destination is not publicly routable."
                return
            data.server.sni=host
            data.server.address=(ip,port)

    def _decision(self,req):
        if self.routes.allowed(req.host,req.path,req.port,req.scheme,req.method):
            return True,"explicit-route"
        if self.external.route(req.host,req.path,req.port,req.scheme,req.method):
            return True,"external-mcp"
        return decision(req.host,req.method,req.path,req.port,req.scheme,self.provider)

    def requestheaders(self, flow):
        try:
            req=flow.request
            allowed, reason=self._decision(req)
            if allowed and req.pretty_host.lower().rstrip('.') != req.host.lower().rstrip('.'):
                allowed, reason = False, 'host-mismatch'
            if allowed and reason=='explicit-route':
                length=req.headers.get('content-length','0').strip()
                if (req.headers.get('transfer-encoding') or req.headers.get('upgrade') or not re.fullmatch(r'[0-9]{1,7}',length) or int(length)>MAX_BODY
                    or len(req.headers.fields)>128 or sum(len(k)+len(v) for k,v in req.headers.fields)>32768):
                    allowed,reason=False,'explicit-route-framing'
                else: req.stream=False
            if allowed and reason in ('catalog-readonly','metadata-post','mcp-control','external-mcp'):
                # GET/DELETE are strictly bodyless. POST is buffered and limited
                # to the reviewed metadata-only JSON envelope in request().
                is_post = reason in ('metadata-post','mcp-control','external-mcp') and req.method == 'POST'
                length = req.headers.get('content-length','0').strip()
                bad_framing = bool(req.headers.get('transfer-encoding') or req.headers.get('upgrade'))
                if is_post:
                    if (bad_framing or not re.fullmatch(r'[0-9]{1,6}', length)
                        or int(length)>(MAX_RPC if reason=="external-mcp" else MAX_POST)
                        or req.headers.get('content-encoding','identity').lower()!='identity'
                        or req.headers.get('content-type','').split(';',1)[0].strip().lower()!='application/json'):
                        allowed, reason = False, 'metadata-body-framing'
                elif bad_framing or length != '0':
                    allowed, reason = False, 'catalog-body-or-upgrade'
                if allowed:
                    req.stream = False
                    if (reason=='catalog-readonly' and req.host.lower().rstrip('.')=='chatgpt.com'
                        and not self.metadata_scope.directory_allowed(req.path)):
                        allowed, reason = False, 'unverified-pagination-token'
            if not allowed:
                self.blocked(flow,reason)
            else:
                self.counts['allowed']+=1
                self.note(flow, 'allowed')
        except Exception:
            self.blocked(flow,'policy-error')
    def request(self, flow):
        # HTTP/2 may deliver request body DATA without Content-Length.
        # Never pass any body, including a streamed/unavailable body, to a
        # read-only catalog endpoint. Do not inspect or retain its contents.
        if flow.response is not None:
            return
        try:
            req=flow.request
            allowed, reason=self._decision(req)
            if not allowed:
                self.blocked(flow,reason)
            elif reason == 'explicit-route':
                if not isinstance(req.raw_content,bytes) or len(req.raw_content)>MAX_BODY:
                    self.blocked(flow,'explicit-route-body')
                else: flow.metadata['aipf_explicit_route']=True
            elif reason == 'catalog-readonly':
                if req.raw_content != b'':
                    self.blocked(flow,'catalog-body')
                elif req.host.lower().rstrip('.')=='chatgpt.com' and req.path.partition('?')[0] in DIRECTORY_PATHS:
                    if not self.metadata_scope.directory_allowed(req.path):
                        self.blocked(flow,'unverified-pagination-token')
                    else:
                        flow.metadata['aipf_directory_verified']=True
            elif reason == 'metadata-post':
                if not self.metadata_scope.batch_allowed(req.raw_content):
                    self.blocked(flow,'unverified-connector-metadata-body')
            elif reason == 'external-mcp':
                scope=self.external.route(req.host,req.path,req.port,req.scheme,req.method)
                if req.method=='POST':
                    method=scope.post(req.raw_content,req.headers)
                    if method is None:
                        self.blocked(flow,'external-mcp-unapproved-rpc')
                    else:
                        flow.metadata['aipf_external_mcp_method']=method
                elif req.raw_content!=b'' or not scope.mcp_http_allowed(req.method,req.headers):
                    self.blocked(flow,'external-mcp-unverified-session')
                else:
                    flow.metadata['aipf_external_mcp_method']=req.method
            elif reason == 'mcp-control':
                if req.method=='POST':
                    method=self.metadata_scope.mcp_post_method(req.raw_content,req.headers)
                    if method is None:
                        self.blocked(flow,'unapproved-mcp-rpc')
                    else:
                        flow.metadata['aipf_mcp_method']=method
                elif req.raw_content!=b'' or not self.metadata_scope.mcp_http_allowed(req.method,req.headers):
                    self.blocked(flow,'unverified-mcp-session')
                else:
                    flow.metadata['aipf_mcp_method']=req.method
        except Exception:
            self.blocked(flow,'policy-error')

    def responseheaders(self, flow):
        if self.provider == 'claude-remote':
            flow.response.stream = True
        try:
            if flow.metadata.get('aipf_explicit_route') and flow.response.headers.get('content-type','').lower().startswith('text/event-stream'):
                flow.response.stream=True
            ext_method=flow.metadata.get('aipf_external_mcp_method')
            if ext_method and 200<=flow.response.status_code<300:
                req=flow.request
                scope=self.external.route(req.host,req.path,req.port,req.scheme,req.method)
                if ext_method=='initialize': scope.learn_mcp_init(flow.response.headers)
                elif ext_method=='DELETE': scope.forget_mcp(req.headers)
                if flow.response.headers.get('content-type','').lower().startswith('text/event-stream'):
                    flow.response.stream=True
            method=flow.metadata.get('aipf_mcp_method')
            if method and 200<=flow.response.status_code<300:
                if method=='initialize':
                    self.metadata_scope.learn_mcp_init(flow.response.headers)
                elif method=='DELETE':
                    self.metadata_scope.forget_mcp(flow.request.headers)
                if flow.response.headers.get('content-type','').lower().startswith('text/event-stream'):
                    flow.response.stream=True
        except Exception:
            # Failure to learn a session ID means later requests fail closed.
            pass
    def response(self, flow):
        # Only parse the documented directory response to learn opaque tokens
        # and connector IDs for metadata retrieval. Keep only hashes in memory.
        try:
            if (flow.metadata.get('aipf_directory_verified')
                and 200<=flow.response.status_code<300
                and flow.response.headers.get('content-type','').lower().startswith('application/json')
                and isinstance(flow.response.raw_content,bytes)
                and len(flow.response.raw_content)<=MAX_DIRECTORY_RESPONSE):
                body=flow.response.get_content(strict=True)
                if isinstance(body,bytes) and len(body)<=MAX_DIRECTORY_RESPONSE:
                    self.metadata_scope.learn_directory(flow.request.path,body)
        except Exception:
            pass
    def tcp_start(self, flow):
        self.counts['blocked:raw-tcp']+=1
        self.audit_block(flow,'raw-tcp')
        flow.kill()
    def udp_start(self, flow):
        self.counts['blocked:raw-udp']+=1
        self.audit_block(flow,'raw-udp')
        flow.kill()
    def done(self):
        # Categorical counts only: no URLs or user data.
        print('AI Privacy Filter:', dict(self.counts))
addons=[Filter()]
