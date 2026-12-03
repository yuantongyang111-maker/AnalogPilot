"""Dependency-light loopback HTTP API and static workbench assets."""
import argparse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
from urllib.parse import urlparse,parse_qs,unquote
import yaml
from analogpilot.circuits.registry import PROJECT_ROOT
from .service import WorkbenchService

WEB_ROOT=PROJECT_ROOT/'dashboard/workbench'


def make_handler(service):
    class Handler(BaseHTTPRequestHandler):
        protocol_version='HTTP/1.1'
        def log_message(self,format,*args):
            if self.path.startswith('/api/jobs/') and self.command=='GET':return
            super().log_message(format,*args)

        def send(self,data,status=200,content_type='application/json; charset=utf-8',filename=None):
            blob=json.dumps(data,ensure_ascii=False,allow_nan=False).encode('utf-8') if content_type.startswith('application/json') else data
            self.send_response(status);self.send_header('Content-Type',content_type);self.send_header('Content-Length',str(len(blob)))
            if status>=400:
                # Rejected writes may still have an unread body; never reuse that connection.
                self.close_connection=True;self.send_header('Connection','close')
            self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','same-origin')
            self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
            if filename:self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
            try:self.end_headers();self.wfile.write(blob)
            except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass

        def payload(self):
            origin=self.headers.get('Origin')
            if origin and origin not in ('http://'+self.headers.get('Host',''),):raise ValueError('Cross-origin writes are not allowed')
            size=int(self.headers.get('Content-Length','0'))
            if size<1 or size>1024*1024:raise ValueError('Request size must be1byte..1MiB')
            return json.loads(self.rfile.read(size))

        def do_GET(self):
            try:
                parsed=urlparse(self.path);path=unquote(parsed.path);query=parse_qs(parsed.query)
                if path=='/api/health':return self.send({'status':'ok','service':'AnalogPilot workbench','execution':'local trusted backend'})
                if path=='/api/schema':return self.send(service.schema())
                if path=='/api/sessions':return self.send(service.sessions(query.get('q',[''])[0]))
                if path.startswith('/api/sessions/'):return self.send(service.session(path.rsplit('/',1)[-1]))
                if path.startswith('/api/jobs/'):
                    parts=path.strip('/').split('/');jid=parts[2]
                    if len(parts)==3:return self.send(service.job(jid))
                    if parts[3]=='evidence':return self.send(service.evidence(jid))
                    if parts[3]=='download':
                        name=query.get('name',[''])[0];blob=service.download(jid,name)
                        return self.send(blob,content_type='application/octet-stream',filename='analogpilot_'+name)
                if path=='/api/experiments':return self.send(service.experiments())
                if path.startswith('/figures/'):
                    root=PROJECT_ROOT/'docs/figures';file=(root/path.removeprefix('/figures/')).resolve()
                    if not file.is_relative_to(root.resolve()) or not file.is_file() or file.suffix!='.png':raise FileNotFoundError()
                else:
                    file=(WEB_ROOT/('index.html' if path=='/' else path.lstrip('/'))).resolve()
                    if not file.is_relative_to(WEB_ROOT.resolve()) or not file.is_file():raise FileNotFoundError()
                    if file.suffix not in ('.html','.js','.css','.svg','.woff','.woff2','.ttf','.txt','.md'):raise FileNotFoundError()
                mime=mimetypes.guess_type(str(file))[0] or 'application/octet-stream'
                return self.send(file.read_bytes(),content_type=mime)
            except FileNotFoundError:return self.send({'error':'Not found'},404)
            except (ValueError,KeyError,TypeError) as exc:return self.send({'error':str(exc)},400)
            except Exception as exc:return self.send({'error':f'{type(exc).__name__}: {exc}'},500)

        def do_POST(self):
            try:
                path=urlparse(self.path).path;data=self.payload()
                if path=='/api/sessions':return self.send(service.create_session(),201)
                if path=='/api/settings':return self.send(service.update_settings(data))
                parts=path.strip('/').split('/')
                if len(parts)==4 and parts[:2]==['api','sessions']:
                    sid,action=parts[2:]
                    if action=='chat':return self.send(service.chat(sid,data['text'],data.get('mode','auto')))
                    if action=='draft':return self.send(service.update_draft(sid,data['draft'],data.get('expected_version')))
                    if action=='run':return self.send(service.start(sid,data.get('expected_version')),202)
                    if action=='import':
                        text=data.get('text','')
                        if len(text)>131072:raise ValueError('Import is limited to128KiB')
                        value=yaml.safe_load(text)
                        return self.send(service.import_parameters(sid,value))
                if len(parts)==4 and parts[:2]==['api','jobs'] and parts[3]=='cancel':return self.send(service.cancel(parts[2]))
                raise FileNotFoundError()
            except FileNotFoundError:return self.send({'error':'Not found'},404)
            except (ValueError,KeyError,TypeError) as exc:return self.send({'error':str(exc)},400)
            except Exception as exc:return self.send({'error':f'{type(exc).__name__}: {exc}'},500)
    return Handler


def main():
    ap=argparse.ArgumentParser(description='AnalogPilot local three-column workbench')
    ap.add_argument('--host',choices=['127.0.0.1'],default='127.0.0.1');ap.add_argument('--port',type=int,default=8765)
    ap.add_argument('--data-dir');args=ap.parse_args()
    service=WorkbenchService(args.data_dir);server=ThreadingHTTPServer((args.host,args.port),make_handler(service))
    print(f'AnalogPilot workbench: http://{args.host}:{args.port}',flush=True)
    try:server.serve_forever(poll_interval=.25)
    except KeyboardInterrupt:pass
    finally:server.server_close();service.pool.shutdown(wait=False,cancel_futures=True)


if __name__=='__main__':main()
