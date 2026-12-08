"""Public browsing transport with DNS validation and pinned connections.

POST is a transport method, not an authority decision. Only the browser worker
can supply request data; the agent-facing API exposes reading interactions.
"""
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit, urljoin
import base64
import hashlib
import http.client
import ipaddress
import socket
import ssl
import time
import threading
import zlib
try:
    import brotli as _brotli
except ImportError:
    _brotli=None

MAX_BODY=32*1024*1024
MAX_TOTAL=96*1024*1024
MAX_REQUESTS=256
MAX_REQUEST_BODY=2*1024*1024
# Browser-generated headers only. No host profile, proxy credentials or ambient
# authentication is inherited. Cookies belong to the disposable browser context.
REQUEST_HEADERS={
    'accept','accept-language','content-type','origin','referer','range',
    'cookie','x-requested-with','x-same-domain',
    'sec-ch-ua','sec-ch-ua-mobile','sec-ch-ua-platform',
    'sec-fetch-dest','sec-fetch-mode','sec-fetch-site','sec-fetch-user',
    'upgrade-insecure-requests','priority','cache-control','pragma',
    'if-none-match','if-modified-since',
    'x-csrf-token','x-xsrf-token','requestverificationtoken',
    'x-shopify-storefront-access-token','x-algolia-api-key','x-algolia-application-id',
    'x-amz-target','x-amz-date','x-amz-acp-params','x-api-key',
}
RESPONSE_HEADERS={'content-type','content-disposition','location','set-cookie',
                  'content-security-policy','etag','last-modified','cache-control','vary',
                  'access-control-allow-origin','access-control-allow-credentials',
                  'access-control-expose-headers','access-control-allow-headers',
                  'access-control-allow-methods','content-range','accept-ranges','retry-after'}
USER_AGENT='FabSync-Public-Reader/3.0'
BROWSER_USER_AGENT='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36'
DNS_POOL=ThreadPoolExecutor(max_workers=4,thread_name_prefix='public-dns')


class WebAccessError(ValueError):
    pass


def decode_content(body,encoding):
    encoding=(encoding or '').split(',')[0].strip().lower()
    if encoding in {'','identity'}:return body
    if encoding=='br':
        if _brotli is None:raise WebAccessError('The server returned unsupported compressed content.')
        try:
            decoder=_brotli.Decompressor()
            out=bytearray()
            for offset in range(0,len(body),4096):
                chunk=decoder.process(body[offset:offset+4096])
                if chunk:
                    out.extend(chunk)
                    if len(out)>MAX_BODY:raise WebAccessError('The expanded page resource exceeds the read limit.')
            if not decoder.is_finished():raise WebAccessError('The server returned incomplete compressed content.')
            return bytes(out)
        except _brotli.error:raise WebAccessError('The server returned invalid compressed content.') from None
    if encoding not in {'gzip','deflate'}:raise WebAccessError('The server returned unsupported compressed content.')
    try:
        decoder=zlib.decompressobj(31 if encoding=='gzip' else zlib.MAX_WBITS)
        decoded=decoder.decompress(body,MAX_BODY+1)
        if len(decoded)>MAX_BODY or decoder.unconsumed_tail:
            raise WebAccessError('The expanded page resource exceeds the read limit.')
        if not decoder.eof or decoder.unused_data:raise WebAccessError('The server returned incomplete compressed content.')
        return decoded
    except zlib.error:raise WebAccessError('The server returned invalid compressed content.') from None


def public_address(address):
    try:
        ip=ipaddress.ip_address(address)
        if isinstance(ip,ipaddress.IPv6Address):
            if ip.sixtofour or ip.teredo or ip in ipaddress.ip_network('64:ff9b::/96') or ip in ipaddress.ip_network('64:ff9b:1::/48'):
                return False
            if ip.ipv4_mapped:ip=ip.ipv4_mapped
        return ip.is_global and not any((ip.is_multicast,ip.is_reserved,ip.is_loopback,
                                        ip.is_link_local,ip.is_unspecified,ip.is_private))
    except ValueError:return False


def validate_url(value):
    if not isinstance(value,str) or not value or len(value)>8192 or '\\' in value or any(ord(c)<33 or ord(c)==127 for c in value):
        raise WebAccessError('Use a public HTTP(S) URL without whitespace or control characters.')
    try:
        u=urlsplit(value)
        host=(u.hostname or '').rstrip('.').encode('idna').decode('ascii').lower()
        port=u.port or (443 if u.scheme=='https' else 80)
    except (ValueError,UnicodeError):raise WebAccessError('Invalid public URL.') from None
    if u.scheme not in {'http','https'} or not host or u.username is not None or u.password is not None:
        raise WebAccessError('Only credential-free HTTP(S) URLs are supported.')
    if '%' in host or port!=(443 if u.scheme=='https' else 80):
        raise WebAccessError('Only standard public HTTP and HTTPS ports are supported.')
    if host=='localhost' or '.' not in host and ':' not in host or host.endswith(('.localhost','.local','.internal','.test','.invalid','.onion')):
        raise WebAccessError('Local and internal destinations are blocked.')
    try:
        ipaddress.ip_address(host)
    except ValueError:pass
    else:
        if not public_address(host):raise WebAccessError('Non-public network destinations are blocked.')
    authority='['+host+']' if ':' in host else host
    return urlunsplit((u.scheme,authority,u.path or '/',u.query,'')),host,port


def resolve_public(host,port,timeout=5):
    future=DNS_POOL.submit(socket.getaddrinfo,host,port,type=socket.SOCK_STREAM)
    try:records=future.result(timeout=timeout)
    except FutureTimeout:
        future.cancel();raise WebAccessError('Public hostname resolution timed out.') from None
    except OSError:raise WebAccessError('Public hostname resolution failed.') from None
    addresses=list(dict.fromkeys(record[4][0] for record in records))
    if not addresses or any(not public_address(address) for address in addresses):
        raise WebAccessError('The destination resolves to a non-public address; request blocked.')
    return addresses


class PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self,host,port,address,timeout):
        super().__init__(host,port,timeout=timeout);self.address=address
    def connect(self):
        deadline=time.monotonic()+self.timeout
        last=None
        for address in self.address[:4]:
            remaining=deadline-time.monotonic()
            if remaining<=0:break
            try:
                self.sock=socket.create_connection((address,self.port),min(5,remaining));return
            except OSError as exc:last=exc
        raise OSError('Could not connect to a validated public address.') from last


class PinnedHTTPSConnection(PinnedHTTPConnection):
    # HTTPConnection uses this to serialize Host, even with an explicit port.
    default_port=443

    def connect(self):
        super().connect()
        self.sock=ssl.create_default_context().wrap_socket(self.sock,server_hostname=self.host)


@dataclass
class Response:
    url:str
    status:int
    headers:dict
    body:bytes

    def wire(self):
        return {'url':self.url,'status':self.status,'headers':self.headers,
                'body':base64.b64encode(self.body).decode('ascii')}


class PublicReader:
    def __init__(self,timeout=40):
        self.deadline=time.monotonic()+timeout
        self.total=0;self.requests=0;self.visits=[];self.blocked=[]
        self.lock=threading.Lock()

    def fetch(self,url,method='GET',*,follow_redirects=True,body=None,headers=None):
        if method not in {'GET','HEAD','POST','OPTIONS'}:raise WebAccessError('Unsupported browser HTTP method.')
        if body is not None and (not isinstance(body,bytes) or len(body)>MAX_REQUEST_BODY):
            raise WebAccessError('The browser request body exceeds its limit.')
        forwarded={}
        if headers is not None:
            if not isinstance(headers,dict) or len(headers)>100:raise WebAccessError('Invalid browser headers.')
            for name,value in headers.items():
                if not isinstance(name,str) or not isinstance(value,str) or any(c in name+value for c in '\r\n\x00'):
                    raise WebAccessError('Invalid browser headers.')
                key=name.lower()
                if key=='user-agent' and value.startswith('Mozilla/5.0 '):
                    forwarded['user-agent']=value.replace('HeadlessChrome/','Chrome/')[:300]
                elif key in REQUEST_HEADERS or (key.startswith('x-goog-') and 'auth' not in key):
                    forwarded[key]=value
            if sum(len(k)+len(v) for k,v in forwarded.items())>32768:raise WebAccessError('Browser headers exceed their limit.')
        if forwarded.get('content-type','').lower().startswith('multipart/form-data'):
            raise WebAccessError('File uploads are outside public reading.')
        request_body=body
        for _ in range(6 if follow_redirects else 1):
            url,host,port=validate_url(url)
            addresses=resolve_public(host,port)
            with self.lock:
                self.requests+=1
                remaining=self.deadline-time.monotonic()
                if self.requests>MAX_REQUESTS or self.total>=MAX_TOTAL or remaining<=0:
                    raise WebAccessError('This page reached its request, size or time limit.')
            connection=(PinnedHTTPSConnection if url.startswith('https:') else PinnedHTTPConnection)(host,port,addresses,min(10,remaining))
            parts=urlsplit(url);target=parts.path+('?' + parts.query if parts.query else '')
            active_socket=None;timer=None
            try:
                user_agent=forwarded.pop('user-agent',BROWSER_USER_AGENT)
                accept_encoding='gzip, deflate, br' if _brotli is not None else 'gzip, deflate'
                connection.request(method,target,body=request_body,headers={
                    'User-Agent':user_agent,'Accept':'*/*','Accept-Encoding':accept_encoding,'Connection':'close',**forwarded})
                active_socket=getattr(connection,'sock',None)
                def interrupt(sock=active_socket,conn=connection):
                    if sock is not None:
                        try:sock.shutdown(socket.SHUT_RDWR)
                        except OSError:pass
                    conn.close()
                timer=threading.Timer(min(10,max(.01,self.deadline-time.monotonic())),interrupt)
                timer.daemon=True;timer.start()
                response=connection.getresponse()
                length=response.getheader('Content-Length')
                if length and int(length)>MAX_BODY:raise WebAccessError('The page resource exceeds the read limit.')
                body=bytearray()
                if method!='HEAD':
                    while True:
                        if time.monotonic()>=self.deadline:raise WebAccessError('The page reached its time limit.')
                        chunk=response.read1(min(65536,MAX_BODY-len(body)+1))
                        if not chunk:break
                        body.extend(chunk)
                        if len(body)>MAX_BODY:raise WebAccessError('The page resource exceeds the read limit.')
                    if length and len(body)!=int(length):raise WebAccessError('The server returned an incomplete page resource.')
                    body=decode_content(bytes(body),response.getheader('Content-Encoding','identity').lower())
                else:body=b''
                with self.lock:
                    self.total+=len(body)
                    if len(body)>MAX_BODY or self.total>MAX_TOTAL:raise WebAccessError('The page resource exceeds the read limit.')
                # Preserve site policy and anonymous session cookies, without
                # forwarding compression/length headers for decoded bytes.
                headers={name.lower():value for name,value in response.getheaders()
                         if name.lower() in RESPONSE_HEADERS}
                cookies=[v for k,v in response.getheaders() if k.lower()=='set-cookie']
                if cookies:headers['set-cookie']='\n'.join(cookies)
                result=Response(url,response.status,headers,body)
            except WebAccessError:raise
            except (OSError,http.client.HTTPException,ValueError):
                raise WebAccessError('Public page retrieval failed or timed out.') from None
            finally:
                if timer is not None:timer.cancel()
                connection.close()
            visit={'url':url,'method':method,'status':result.status,'bytes':len(body),
                'sha256':hashlib.sha256(body).hexdigest(),'retrieved_at':datetime.now(timezone.utc).isoformat()}
            if result.headers.get('retry-after'):
                # Keep the server's seconds or HTTP-date value visible to the
                # caller. A refusal is returned as evidence, never auto-retried.
                visit['retry_after']=result.headers['retry-after'][:256]
            self.visits.append(visit)
            if result.status in {301,302,303,307,308} and result.headers.get('location'):
                destination=urljoin(url,result.headers['location'])
                # Reject unsafe redirect targets even if the browser itself will
                # handle the redirect (or rejects it as mixed content first).
                validate_url(destination)
                if not follow_redirects:return result
                if urlsplit(destination).netloc!=urlsplit(url).netloc or urlsplit(destination).scheme!=urlsplit(url).scheme:
                    forwarded={k:v for k,v in forwarded.items()
                               if k not in {'cookie','origin','referer','requestverificationtoken'} and not k.startswith('x-')}
                if result.status==303 and method!='HEAD' or result.status in {301,302} and method=='POST':
                    method='GET';request_body=None;forwarded.pop('content-type',None)
                url=destination;continue
            return result
        raise WebAccessError('The page exceeded the redirect limit.')
