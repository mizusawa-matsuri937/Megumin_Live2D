"""Local, finite numerical test harness. Pass absolute path to the temporary npm node_modules."""
import base64, sys, json, hashlib, struct
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
D=Path(__file__).resolve().parents[1]
N=Path(sys.argv[1]).resolve()
lib={'/three.js':N/'three/build/three.module.js','/three.core.js':N/'three/build/three.core.js',
     '/vrm.js':N/'@pixiv/three-vrm/lib/three-vrm.module.js',
     '/loaders/GLTFLoader.js':N/'three/examples/jsm/loaders/GLTFLoader.js',
     '/utils/BufferGeometryUtils.js':N/'three/examples/jsm/utils/BufferGeometryUtils.js',
     '/utils/SkeletonUtils.js':N/'three/examples/jsm/utils/SkeletonUtils.js',
     '/Relay.vrm':D/'probe/Relay.vrm','/':D/'src/viewer.html'}
V={n:json.loads((N/n/'package.json').read_text())['version'] for n in ['three','@pixiv/three-vrm']}
assert V=={'three':'0.187.0','@pixiv/three-vrm':'3.6.1'}
class Check(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def valid(self):return self.headers['Host']==host
    def do_GET(self):
        p=urlparse(self.path).path
        if not self.valid() or p not in lib:return self.send_error(404)
        b=lib[p].read_bytes()
        self.send_response(200)
        self.send_header('Content-Type',{'/':'text/html; charset=utf-8','/Relay.vrm':'model/gltf-binary'}.get(p,'application/javascript'))
        self.send_header('Content-Length',str(len(b)))
        self.send_header('Cache-Control','no-store')
        self.end_headers();self.wfile.write(b)
    def do_POST(self):
        if not self.valid() or self.headers.get('Origin')!='http://'+host or self.path!='/proof':return self.send_error(403)
        length=int(self.headers.get('Content-Length','0'))
        if not 0<length<10000000:return self.send_error(413)
        data=json.loads(self.rfile.read(length))
        snaps=data.pop('frames')
        assert set(snaps)=={'front','blink','aa','spring','side'}
        for k,v in snaps.items():
            raw=base64.b64decode(v.split(',',1)[1],validate=True)
            assert raw[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',raw[16:24])==(1200,1200)
            (D/'probe'/(k+'.png')).write_bytes(raw)
        data['version']=V
        data['sha256']=hashlib.sha256(lib['/Relay.vrm'].read_bytes()).hexdigest()
        (D/'probe/independent.json').write_text(json.dumps(data,indent=2)+'\n')
        self.send_response(204);self.end_headers()
srv=ThreadingHTTPServer(('127.0.0.1',0),Check)
host='127.0.0.1:'+str(srv.server_port)
print('http://'+host+'/',flush=True)
try:srv.serve_forever()
except KeyboardInterrupt:srv.server_close()
