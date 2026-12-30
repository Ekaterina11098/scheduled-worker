import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {dueSlot,completeBoth} from './policy.mjs';
import {checkMorning,morningState} from './morning.mjs';
let handler,calls=[],fail=false,finished=false;
globalThis.__clockPolicy={dueSlot,completeBoth};
globalThis.__checkMorning=checkMorning;
globalThis.__postgres=()=>{
 const sql=async(strings,...values)=>{
  const query=strings.join('?');calls.push({query,values});
  if(fail)throw Error('DB unavailable');
  if(query.includes('select id,payload') && finished){
   const slot=dueSlot(new Date());
   if(values[0].length===2){
    const state={status:'complete',summary:{status:'confirmed'},scopes:Object.fromEntries(['token_1','token_2','token_3'].map(c=>[c,{status:'complete'}]))};
    return values[0].map(id=>({id,payload:JSON.stringify(state)}));
   }
   const state={cycle_slot:slot,status:'complete',scopes:{token_3:{status:'complete'}},summary:{cycle_slot:slot,status:'confirmed'}};
   return values[0].map((id,i)=>({id,payload:JSON.stringify(i%2===0?state:{cycle_slot:slot,status:'confirmed'})}));
  }
  return [];
 };sql.end=async()=>{};return sql;
};
globalThis.Deno={env:{get:name=>name==='SUPABASE_DB_URL'?'postgres://isolated-test':undefined},serve:fn=>{handler=fn;}};
const hash=createHash('sha256').update('test-clock-secret').digest('hex');
let source=await readFile(new URL('./index.ts',import.meta.url),'utf8');
source=source.replace(/^import postgres.*$/m,'const postgres=globalThis.__postgres;').replace(/^import \{ checkMorning \}.*$/m,'const checkMorning=globalThis.__checkMorning;').replace(/^import \{ dueSlot, completeBoth \}.*$/m,'const {dueSlot,completeBoth}=globalThis.__clockPolicy;').replace(/const expected=['"][a-f0-9]+['"];/,'const expected='+JSON.stringify(hash)+';');
await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const req=()=>new Request('https://example.org',{method:'POST',headers:{'x-china-clock-key':'test-clock-secret'},body:'{}'});
let r=await handler(req());assert.equal(r.status,200);assert.equal((await r.json()).status,'queued');
assert.ok(calls.some(c=>c.values.some(v=>typeof v==='string'&&v.startsWith('china-collection-request:'))));
calls=[];r=await handler(new Request('https://example.org',{method:'POST',headers:{'x-china-clock-key':'wrong'}}));assert.equal(r.status,401);assert.equal(calls.length,0);
finished=true;calls=[];r=await handler(req());assert.equal((await r.json()).status,'complete');assert.ok(!calls.some(c=>c.values.some(v=>typeof v==='string'&&v.startsWith('china-collection-request:'))));
fail=true;r=await handler(req());assert.equal(r.status,503);
console.log('Clock preserves authentication, queues missing cycles without GitHub credentials, skips completed cycles and fails closed on database outages');

const completeMorning={status:'complete',summary:{status:'confirmed'},scopes:Object.fromEntries(['token_1','token_2','token_3'].map(c=>[c,{status:'complete'}]))};
assert.equal(morningState(new Date('2026-12-30T06:00:00Z'),completeMorning,completeMorning).status,'complete');
assert.equal(morningState(new Date('2026-12-30T06:00:00Z'),{},{}).status,'requested');
assert.equal(morningState(new Date('2026-12-30T11:00:00Z'),{},{}).status,'outside_window');
finished=false;fail=false;calls=[];
r=await handler(new Request('https://example.org',{method:'POST',headers:{'x-china-clock-key':'test-clock-secret'},body:JSON.stringify({verify:true})}));
assert.equal(r.status,200);assert.ok(!calls.some(c=>c.values.some(v=>typeof v==='string'&&/^(china|morning)-collection-request:/.test(v))));
console.log('Real morning module is loaded; morning windows and verification request suppression pass');
