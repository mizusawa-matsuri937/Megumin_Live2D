const fs=require('node:fs'),assert=require('node:assert/strict')
process.chdir(__dirname)
const html=fs.readFileSync('../review.html','utf8')
const data=JSON.parse(fs.readFileSync('../review_data.js','utf8').split(' = ').slice(1).join(' = ').trim().replace(/;$/,''))
const baseRecords=data.records,recordByUid=new Map(baseRecords.map(r=>[r.uid,r])),overrides={}
const getFn=name=>{
 const i=html.indexOf('  function '+name+'(')
 assert(i!==-1)
 const j=html.indexOf('\n  }',i)
 assert(j>i)
 return html.slice(i,j+4)
}
let saved
const {importJsonlText,buildExportRecords,defaultInstruct}=new Function('baseRecords','recordByUid','overrides','saveStorage','refreshAll','showToast',
 ['getMergedRecord','importJsonlText','buildExportRecords','defaultInstruct'].map(getFn).join('\n')+'\nreturn {importJsonlText,buildExportRecords,defaultInstruct}')(baseRecords,recordByUid,overrides,()=>{saved=JSON.stringify(overrides)},()=>{},()=>{})
const raw=fs.readFileSync('codex_reviewed_691.jsonl','utf8')
const rows=raw.trim().split('\n').map(x=>JSON.parse(x))
importJsonlText(raw)
const got=buildExportRecords()
assert.equal(Object.keys(JSON.parse(saved)).length,691)
assert.equal(got.length,691)
const diff={}
for(const [i,r] of rows.entries()){
 assert.equal(r.instruct,defaultInstruct(r.emotion,r.flavor_hint))
 assert.deepEqual(Object.keys(got[i]),Object.keys(r))
 for(const k of Object.keys(r)){
  if(['confidence','acoustic_note'].includes(k)){if(r[k]!==got[i][k])diff[k]=(diff[k]||0)+1;continue}
  assert.deepEqual(got[i][k],r[k],r.uid+' '+k)
 }
}
console.log('review.html imported & exported',got.length,'unverified',got.filter(r=>!r.verified).length,'edited',got.filter(r=>r.edited).length,'base-only fields',diff)
const vm=require('node:vm'),path=require('node:path')
const page=fs.readFileSync('round2_review.html','utf8')
const adapter=page.split('<script>')[1].split('</script>')[0]
function element(){
 return {dataset:{},value:'',style:{},hidden:false,files:[],classList:{add(){},remove(){},toggle(){}},appendChild(){},removeChild(){},addEventListener(){},querySelector(){return null},querySelectorAll(){return []},scrollIntoView(){},setAttribute(){},innerHTML:''}
}
const nodes={},document={getElementById:k=>nodes[k]??=element(),createElement:element,createDocumentFragment:element,addEventListener(){},querySelectorAll(){return []}}
const sandbox={document,window:{MEGUMIN_REVIEW_DATA:data,addEventListener(){}},setTimeout(){},clearTimeout(){},localStorage:{getItem(){return null},setItem(k,v){saved=v}},console}
vm.runInNewContext(adapter.replace('  init();','  globalThis.qa={init,buildExportRecords,importJsonlText,updateOverride,filtered:()=>filtered,mode:m=>{filterMode=m;refreshAll(false)},base:WAV_BASE};'),sandbox,{timeout:3000})
;(async()=>{
 const q=sandbox.qa
 await q.init()
 const exportState=()=>JSON.parse(JSON.stringify(q.buildExportRecords()))
 assert.deepEqual(exportState(),rows)
 assert.deepEqual(Array.from(q.filtered(),r=>r.uid).sort(),rows.filter(r=>!r.verified).map(r=>r.uid).sort())
 const md=fs.readFileSync('codex_audit_report.md','utf8').split('## 终审清单')[1].split('## 重复对听附表')[0]
 const uidOrder=segment=>Array.from(segment.matchAll(/\[((?:OLD|NEW)_\d+)\]/g),x=>x[1])
 assert.deepEqual(Array.from(q.filtered(),r=>r.uid),uidOrder(md))
 q.mode('audit_first')
 assert.deepEqual(Array.from(q.filtered(),r=>r.uid),uidOrder(md.split('### 5.')[0]))
 console.log('priority filter',q.filtered().length,'first',q.filtered()[0].uid)
 q.mode('unverified')
 for(const r of rows)assert(fs.existsSync(path.join(q.base,r.uid+'.wav')))
 const t=rows.find(r=>!r.verified)
 q.updateOverride(t.uid,{verified:true})
 assert.equal(exportState().find(r=>r.uid===t.uid).verified,true)
 q.importJsonlText(raw)
 assert.deepEqual(exportState(),rows)
 console.log('round2_review.html initial, filter, edit, reimport, export and WAV paths OK',rows.length,'x',Object.keys(rows[0]).length)
})().catch(e=>{console.error(String(e).slice(0,500),e.stack.slice(-450));process.exitCode=1})
