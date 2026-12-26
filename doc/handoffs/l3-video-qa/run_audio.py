"""Local fixture. Invoke only in a scratch copy. Uses an in-process Studio handler and local mock model."""
import os, pathlib, sys, threading, subprocess, socket, http.server, json, time, contextlib
from unittest.mock import Mock
root=pathlib.Path(__file__).resolve().parents[1]
studio=root/'integrated/Megumin_Live2D_Studio'
pet=root/'integrated/Megumin_Desktop_Pet'
assert not (studio/'.env').exists()
sys.path[:0]=[str(studio),str(studio/'tests')]
os.chdir(studio)
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',VIDEO_ASR_PRELOAD='0',VIDEO_ASR_LANGUAGE='auto',LLM_ENV_FILE='/dev/null')
from suite_l3_low_latency import L3LowLatencyTests,_invoke_json,_DelayedChunkStream,event,response
import server,llm_client
fixture=L3LowLatencyTests()
fixture.setUp()
fixture.now=time.time()
fixture.hub.update_sync_state({"global_muted":True})
_,sub,events=fixture.hub.subscribe("pet-main","pet")
go=threading.Event()
shown=threading.Event()
page_ready=threading.Event()
fixture.hub.update_lease(client_id="pet-main",client_kind="pet",action="acquire")
pool=Mock(spec=llm_client.KeepAliveHTTPSPool)
fixture.app.llm_client._pool=pool
received=[]
def stream(*args,**kw):
    obj=json.loads(kw['body'])
    text=json.dumps(obj,ensure_ascii=False)
    rain='雨伞' in text and '蓝色' in text and any(p in text for p in ['7点','七点','7:00','7：00'])
    matched=rain and '近期视频语音转写' in text
    print('WIRE',obj['model'],'facts=',matched,'images=',text.count('data:image/'),flush=True)
    received.append(matched)
    seg=[dict(zh='还好提前看了天气！',ja='',lang='zh',emotion='happy')] if matched else []
    line=json.dumps(dict(segments=seg,visual_gist='画面平静'),ensure_ascii=False)
    return _DelayedChunkStream([(event({'type':'response.output_text.delta','delta':line}),.02),
        (event({'type':'response.completed','response':response(line)}),.03)])
pool.open_stream.side_effect=stream
class Handler(server.StudioHandler):
    def log_message(self,*a): pass
    def _handle_get(self,head_only=False):
        if self.path=='/api/video-asr/identity':return super()._handle_get(head_only=head_only)
        if self.path in ("/played","/test_error"):
            print(self.path,flush=True)
            return self._send_json(200,{})
        if self.path=='/tick':
            page_ready.set()
            while not sub.queue.empty(): events.append(sub.queue.get())
            wire=[json.loads(fixture.hub.format_sse_frame(e).decode().split('data: ')[1]) for e in events if e]
            events.clear()
            return self._send_json(200,dict(go=go.is_set(),events=wire))
        if self.path=='/shown':
            if received==[False,True]: shown.set()
            print("VISIBLE_BUBBLE",flush=True)
            return self._send_json(200,{})
        assets={'/':(root/'qa/Controlled.html','text/html; charset=utf-8'),'/test.webm':(root/'media/L3Fixture.webm','video/webm')}
        for name in ['dialogue-controller','audio-dynamics','choreography-director']:
            assets['/js/'+name+'.js']=(studio/'js'/(name+'.js'),'text/javascript')
        if self.path in assets:
            path,mime=assets[self.path]
            data=path.read_bytes()
            self.send_response(200)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        self._send_json(404,{})
    def do_POST(self):
        if self.path not in ['/api/perception/screen','/api/proactive/trigger']:return self._send_json(404,{})
        req=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        fixture.now=time.time()
        status,res=_invoke_json(fixture.app,'POST',self.path,req)
        if self.path=='/api/proactive/trigger' and not go.is_set():
            go.set()
        print('HTTP',status,len(req.get('audio_captions') or []),res.get('outcome'),res.get('caption_count'),flush=True)
        self._send_json(status,res)
    def do_DELETE(self): self._send_json(404,{})
def main():
    panel='--panel' in sys.argv
    child=None
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler) as srv:
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            port=s.getsockname()[1]
        thread=threading.Thread(target=srv.serve_forever,daemon=True)
        thread.start()
        try:
            server.ensure_video_asr_worker(port)
            for _ in range(120):
                if server._video_asr_identity():break
                time.sleep(.1)
            else:raise RuntimeError('ASR identity unavailable')
            env=dict(os.environ,QA_MEDIA=str(root/'media'),QA_STUDIO=str(srv.server_port),QA_ASR=str(port))
            if panel:
                import tempfile
                profile=tempfile.mkdtemp(dir=root,prefix='profile.')
                child=subprocess.Popen(['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','--headless','--mute-audio',
                    '--no-first-run','--no-default-browser-check','--disable-sync','--disable-background-networking',
                    '--disable-component-update','--autoplay-policy=no-user-gesture-required','--user-data-dir='+profile,
                    'http://127.0.0.1:'+str(srv.server_port)+'/'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                assert page_ready.wait(12), "test page not ready"
            key='testOwnMovie' if panel else 'testSamples'
            r=subprocess.run(['swift','test','--skip-build','--filter','LocalChecks.'+key],cwd=pet,env=env,timeout=75)
            if panel:print('DELIVERED',sum(received),len(received),flush=True)
            assert r.returncode==0 and (not panel or received == [False,True])
            if panel: assert shown.wait(1)
        finally:
            if child and child.poll() is None:
                child.terminate()
                try:child.wait(4)
                except subprocess.TimeoutExpired:child.kill();child.wait()
            srv.shutdown()
            thread.join(2)
            server.stop_spawned_worker()
            fixture.doCleanups()
if __name__=='__main__': main()
