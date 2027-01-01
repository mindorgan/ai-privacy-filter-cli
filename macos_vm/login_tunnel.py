"""Local CONNECT-only identity tunnel. No TLS interception or payload logging."""
import ipaddress
import re
import select
import socket
import socketserver
import threading

LOGIN_HOSTS={
    "codex":{"auth.openai.com","auth0.openai.com"},
    "claude":{"claude.ai","api.anthropic.com","platform.claude.com","console.anthropic.com"},
    "agy":{"accounts.google.com","oauth2.googleapis.com","www.googleapis.com","antigravity.google","daily-cloudcode-pa.googleapis.com"}
}
class LoginTunnel:
    def __init__(self, port, provider="codex"):
        self.allowed=frozenset(LOGIN_HOSTS[provider])
        self.active=set()
        self.denied=set()
        self.report_denies=False
        self.lock=threading.Lock()
        self.closed=False
        self.slots=threading.BoundedSemaphore(12)
        owner=self
        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                if not owner.slots.acquire(blocking=False):return
                upstream=None
                try:
                    self.request.settimeout(10)
                    data=b""
                    while b"\r\n\r\n" not in data and len(data)<16384:
                        packet=self.request.recv(4096)
                        if not packet:return
                        data+=packet
                    if b"\r\n\r\n" not in data or len(data)>16384:
                        self.request.sendall(b"HTTP/1.1 400 Bad Request\r\nConnection: close\r\n\r\n");return
                    headers,extra=data.split(b"\r\n\r\n",1)
                    first=headers.split(b"\r\n",1)[0]
                    match=re.fullmatch(rb"CONNECT ([a-z0-9.-]+):443 HTTP/1\.[01]",first)
                    host=match.group(1).decode() if match else ""
                    if host not in owner.allowed:
                        # Diagnostic only: never print arbitrary host labels,
                        # URLs, headers, query strings or payloads.
                        if owner.report_denies and host in {
                            "cloudcode-pa.googleapis.com","daily-cloudcode-pa.googleapis.com",
                            "aicode.googleapis.com","play.googleapis.com","people.googleapis.com",
                            "www.gstatic.com","accounts.google.com","oauth2.googleapis.com",
                            "www.googleapis.com","antigravity.google"
                        }:
                            with owner.lock:
                                if host not in owner.denied:
                                    owner.denied.add(host)
                                    print("Login tunnel refused known host:",host,flush=True)
                        self.request.sendall(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n");return
                    # Restrict DNS answers to public IP space and connect to
                    # the vetted sockaddr; TLS verification stays in guest.
                    for fam,typ,proto,_,addr in socket.getaddrinfo(host,443,socket.AF_UNSPEC,socket.SOCK_STREAM):
                        if not ipaddress.ip_address(addr[0]).is_global:continue
                        candidate=socket.socket(fam,typ,proto)
                        candidate.settimeout(5)
                        try:candidate.connect(addr)
                        except OSError:candidate.close();continue
                        upstream=candidate;break
                    if upstream is None:
                        self.request.sendall(b"HTTP/1.1 502 Bad Gateway\r\nConnection: close\r\nContent-Length: 0\r\n\r\n");return
                    with owner.lock:
                        if owner.closed:return
                        owner.active.update((self.request,upstream))
                    self.request.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                    if extra:upstream.sendall(extra)
                    # Only encrypted bytes are forwarded; do not store/inspect
                    # headers, tokens, certificates, or the HTTP request body.
                    sockets=[self.request,upstream]
                    for s in sockets:s.settimeout(10)
                    while not owner.closed:
                        ready,_,_=select.select(sockets,[],[],120)
                        if not ready:break
                        for s in ready:
                            chunk=s.recv(32768)
                            if not chunk:return
                            (upstream if s is self.request else self.request).sendall(chunk)
                except (OSError,ValueError):
                    # Connection errors intentionally omit credentials and payloads.
                    pass
                finally:
                    with owner.lock:
                        owner.active.discard(self.request)
                        if upstream:owner.active.discard(upstream)
                    if upstream:upstream.close()
                    owner.slots.release()
        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address=False
            daemon_threads=True
        self.server=Server(("127.0.0.1",port),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.port=port

    def poll(self):
        return None if self.thread.is_alive() and not self.closed else 1

    def close(self):
        with self.lock:
            self.closed=True
            for s in list(self.active):
                try:s.shutdown(socket.SHUT_RDWR);s.close()
                except OSError:pass
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def verify_denies(self):
        for host in ("privacy-filter.invalid","chatgpt.com","api.openai.com","127.0.0.1"):
            with socket.create_connection(("127.0.0.1",self.port),timeout=2) as s:
                s.sendall(f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n".encode())
                assert b" 403 " in s.recv(1024).split(b"\r\n")[0],host
        print("PASS login tunnel refuses all non-identity canaries",flush=True)
