"""Exercise speculative speech without a server, screen or real audio."""
import subprocess
import unittest
from pathlib import Path


class L3PrefetchTests(unittest.TestCase):
    def test_silent_draft_lease_cancel_and_final_playback(self):
        subprocess.run(["node", "--input-type=module", "-e", r"""
import assert from 'node:assert/strict';
import { DialogueController } from './js/dialogue-controller.js';
const tick = () => new Promise(resolve => setImmediate(resolve));
const owner = 'pet-main';
const lease = {owner_client_id:owner, lease_epoch:5, lease_expires_at:150};
const packet = {
  utterance_id:'u1', should_speak:true, audio_target_client_id:owner,
  lease_epoch:5, segments:[{lang:'ja',ja:'本当？',zh:'真的？',emotion:'happy'}],
};
const preview = {...packet, phase:'prefetch'};
const cancel = {phase:'cancel', utterance_id:'u1'};
const pcm = {test:true};
const calls = [];
let now = 100;
let synth = async () => ({audioBuffer:pcm});
let opts = {};
const ctrl = new DialogueController({
  clientId:owner, clientKind:'pet', nowFn:()=>now, subtitleFadeDelayMs:0,
  getTtsOptions:()=>opts,
  eventSourceImpl:class {constructor(url){this.url=url;} close(){}},
  fetchImpl:async()=>{calls.push('lease');throw Error('unexpected request')},
  audioBus:{
    supportsAudioStartSync:true, stop(){},
    synthesizeWav(p,o){
      calls.push('prefetch');
      assert.equal(p.client_id,owner);assert.equal(p.lease_epoch,5);
      assert.equal(o.skipReplayWav,true);assert.equal(o.preferBinaryWav,true);
      return synth(p,o);
    },
    async playDecodedBuffer(val,o){
      assert.equal(val,pcm);calls.push('play');o.onAudioStart();return {};
    },
    async speakStream(p,o){calls.push('stream:'+p.lang);o.onAudioStart();return {chunks:1}},
  },
  onSegmentStart:()=>calls.push('segment'),
  onProactiveUtterance:()=>calls.push('published'),
  onHistoryChange:()=>calls.push('history'),
});
assert.match(ctrl.connectEventStream().url,/&l3_prefetch=1$/);
const send = p=>ctrl.ingestSseEvent('proactive_utterance',p);
const settings = p=>ctrl.ingestSseEvent('settings_changed',p);
const reset = () => {
  settings({screen_mode:'L3',voice_lang_mode:'auto',model_profile:'openai_luna',
            global_muted:false,pet_focus_mode:'normal',audio_lease:lease});
  calls.length=0;
};
reset();
send(preview);send(preview);
await tick();
assert.deepEqual(calls,['prefetch']);
assert.equal(ctrl.state,'idle');
assert.equal(ctrl._activeProactiveUtterance,null);
send({...cancel,utterance_id:'other'});
send(packet);await tick();
assert.deepEqual(calls,['prefetch','published','play','segment']);
assert.equal(ctrl._l3Prefetch,null);
assert.equal(ctrl.state,'idle');

for (const action of [
  ()=>send(cancel), ()=>ctrl.interrupt({notifyServer:false}),
  ()=>settings({screen_mode:'L0'}),()=>settings({global_muted:true}),
  ()=>settings({pet_focus_mode:'silent_bubble'}),()=>settings({voice_lang_mode:'zh'}),
  ()=>settings({model_profile:'deepseek'}),()=>ctrl.setAudioLease({...lease,lease_epoch:6}),
  ()=>ctrl.setAudioLease({...lease,owner_client_id:'other'}),
  ()=>ctrl.disconnectEventStream(),
]){
  reset();
  send(preview);await tick();
  const signal=ctrl._l3Prefetch.ctrl.signal;
  action(); await tick();
  assert.ok(signal.aborted);assert.equal(ctrl._l3Prefetch,null);
  assert.deepEqual(calls,['prefetch']);
}
reset();
now=151;send(preview);await tick();
assert.deepEqual(calls,[]);
send({...preview, lease_expires_at:180, lease_epoch:8});await tick();
assert.deepEqual(calls,[]);
assert.equal(ctrl.getAudioLease().lease_expires_at,150);
send({...preview, lease_expires_at:180});await tick();
assert.deepEqual(calls,['prefetch']);
send(cancel);now=100;
reset();
send({...preview,audio_target_client_id:'other'});
send({...preview,lease_epoch:4});
send({...preview,should_speak:false});
settings({voice_lang_mode:'zh'});
send(preview);await tick();
assert.deepEqual(calls,[]);
send(packet);await tick();
assert.deepEqual(calls,['published','stream:zh','segment']);

reset();
send(preview);await tick();
send({...packet,segments:[{...packet.segments[0],ja:'別の言葉です。'}]});await tick();
assert.deepEqual(calls,['prefetch','published','stream:ja','segment']);

reset();
send(preview);await tick();opts={temperature:0.3};send(packet);await tick();
assert.deepEqual(calls,['prefetch','published','stream:ja','segment']);

reset();
synth=async()=>{throw Error('discardable prefetch failure')};
send(preview);await tick();send(packet);await tick();
assert.deepEqual(calls,['prefetch','published','stream:ja','segment']);

reset();
let resolve;
synth=()=>new Promise(r=>resolve=r);
send(preview);await tick();send(packet);await tick();
settings({global_muted:true});resolve({audioBuffer:pcm});await tick();
assert.deepEqual(calls,['prefetch','published']);
assert.equal(ctrl._l3Prefetch,null);
"""], cwd=Path(__file__).resolve().parents[1], timeout=15, check=True)
