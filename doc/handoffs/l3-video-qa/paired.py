"""Offline benchmark. Synthetic model intervals, true HTTP and Web Audio callbacks; no external service."""
import sys, pathlib, os, threading, http.server, subprocess, tempfile, queue, time, uuid, json, math
from unittest.mock import Mock
top=pathlib.Path(__file__).resolve().parents[1]
studio=top/sys.argv[1]/'Megumin_Live2D_Studio'
assert not (studio/'.env').exists()
sys.path[:0]=[str(studio),str(studio/'tests')]
os.chdir(studio)
from suite_l3_low_latency import L3LowLatencyTests,_DelayedChunkStream,_invoke_json,event,response
import llm_client
fixture=L3LowLatencyTests()
fixture.setUp()
_,sub,events=fixture.hub.subscribe('pet-main','pet')
fixture.hub.update_lease(client_id='pet-main',client_kind='pet',action='acquire')
pool=Mock(spec=llm_client.KeepAliveHTTPSPool)
fixture.app.llm_client._pool=pool
scope=str(uuid.uuid4())
hits=[]
first=[]
full=[]
render=[]
done=threading.Event()
def stream(*a,**kw):
    obj=json.loads(kw['body'])
    text=json.dumps(obj,ensure_ascii=False)
    assert obj['model']=='gpt-6.1-terra' and text.count('data:image/')==5
    hits.append('蓝色雨伞' in text)
    line='{"segments":[{"lang":"zh","zh":"看来要下雨了。","ja":"","emotion":"neutral"}],"visual_gist":"远处云层变暗"}'
    cut=line.index('],')+1
    return _DelayedChunkStream([(event({'type':'response.output_text.delta','delta':line[:cut]}),.03),
          (event({'type':'response.output_text.delta','delta':line[cut:]})+event({'type':'response.completed','response':response(line)}),.080)])
pool.open_stream.side_effect=stream
class Local(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def data(self,b,mime='text/html'):
        self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        if self.path=='/':return self.data((top/'qa/paired.html').read_bytes())
        if self.path in ['/js/tts-audio-bus.js','/js/audio-dynamics.js']:
            return self.data((studio/self.path[1:]).read_bytes(),'text/javascript')
        self.send_error(404)
    def do_POST(self):
        if self.path=='/done':
            render.extend(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            self.data(b'ok');done.set();return
        assert self.path=='/round'
        fixture.now+=10
        fixture.hub.update_lease(client_id='pet-main',client_kind='pet',action='acquire')
        _,req=fixture._stage_inline_payload(5,title='L3Fixture 第1集',ocr_text='')
        req.update(observation_id=str(uuid.uuid4()),audio_scope=scope,permission_denied=False,capture_degraded=False,
                   caption_version=len(full)+1,audio_captions=[dict(seconds_ago=1.0,text="明天早上七点，记得带上蓝色雨伞。")])
        self.send_response(200);self.send_header('Content-Type','application/x-ndjson');self.end_headers()
        start=time.monotonic()
        def on_first():
            while True:
                ev=sub.queue.get(timeout=3)
                if ev and ev['type']=='proactive_utterance' and ev['payload'].get('phase')=='stream_start':
                    first.append(1000*(time.monotonic()-start))
                    self.wfile.write(b'1\n');self.wfile.flush();return
        t=threading.Thread(target=on_first);t.start()
        code,res=_invoke_json(fixture.app,'POST','/api/proactive/trigger',req)
        full.append(1000*(time.monotonic()-start))
        t.join()
        assert code==200 and res.get('accepted')
        self.wfile.write(b'2\n')
def summary(xs):
    xs=sorted(xs)
    return [round(xs[math.ceil(len(xs)*p)-1],2) for p in [.50,.95,1.0]]
with http.server.ThreadingHTTPServer(('127.0.0.1',0),Local) as srv, tempfile.TemporaryDirectory() as tmp:
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    c=subprocess.Popen(['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','--headless','--mute-audio','--no-first-run','--disable-sync','--disable-background-networking','--disable-component-update','--autoplay-policy=no-user-gesture-required','--user-data-dir='+tmp,'http://127.0.0.1:'+str(srv.server_port)+'/'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        assert done.wait(40)
        assert len(hits)==len(first)==len(full)==len(render)==30 and min(render)>0
        print('PAIRED',sys.argv[1],len(hits),sum(hits),summary(first),summary(render),summary(full))
    finally:
        c.terminate();c.wait(timeout=5);srv.shutdown();fixture.doCleanups()
