import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {webcrypto} from 'node:crypto';
const helper=await import('./supabase-auth.js');
const get=env=>name=>env[name];
assert.equal(helper.serverKey(get({SUPABASE_SECRET_KEYS:'{"default":"sb_secret_test"}',SUPABASE_SERVICE_ROLE_KEY:'legacy'})),'sb_secret_test');
assert.equal(helper.serverKey(get({SUPABASE_SECRET_KEYS:'{"other":"sb_secret_other"}'})),'sb_secret_other');
assert.equal(helper.serverKey(get({SUPABASE_SECRET_KEYS:'bad',SUPABASE_SERVICE_ROLE_KEY:'legacy'})),'legacy');
assert.equal(helper.serverKey(get({})), '');
assert.equal(helper.databaseHeaders('sb_secret_test').Authorization,undefined);
assert.equal(helper.databaseHeaders('legacy').Authorization,'Bearer legacy');
const token='offline-test-token';
const digest=Buffer.from(await webcrypto.subtle.digest('SHA-256',new TextEncoder().encode(token))).toString('hex');
let source=readFileSync(new URL('./index.ts',import.meta.url),'utf8').replace(/^import .*;\n/gm,'').replace(/const AUTH_HASH="[a-f0-9]+";/,`const AUTH_HASH="${digest}";`);
async function exercise({key='sb_secret_test',authorized=true,mode='supabase_key_probe',http=200,envMissing=false}={}){
 let handler;const calls=[];
 const env=envMissing?{}:{SUPABASE_URL:'https://example.test',SUPABASE_SECRET_KEYS:JSON.stringify({default:key}),SUPABASE_SERVICE_ROLE_KEY:'legacy',OZON_CLIENT_ID:'test',OZON_API_KEY:'test'};
 const context={...helper,crypto:webcrypto,TextEncoder,Response,AbortSignal,Date,JSON,Map,Set,setTimeout,FUNNEL_METRICS:[],Deno:{env:{get:get(env)},serve:f=>handler=f},fetch:async(url,options)=>{calls.push({url,options});return new Response(url.endsWith('rpc/ozon_analytics_claim')?'false':'[]',{status:http});}};
 vm.runInNewContext(source,context);
 const response=await handler(new Request('https://example.test/function',{method:'POST',headers:{'x-ozon-bridge-token':authorized?token:'wrong','Content-Type':'application/json'},body:JSON.stringify({mode})}));
 return {response,body:await response.json(),calls};
}
let r=await exercise();assert.equal(r.response.status,200);assert.equal(r.body.key_type,'new_secret');assert.equal(r.calls.length,1);assert.ok(r.calls[0].url.endsWith('ozon_analytics_runs?select=id&limit=0'));assert.equal(r.calls[0].options.method,undefined);assert.equal(r.calls[0].options.headers.Authorization,undefined);assert.ok(!JSON.stringify(r.body).includes('sb_secret_test'));
r=await exercise({authorized:false});assert.equal(r.response.status,401);assert.equal(r.calls.length,0);
r=await exercise({envMissing:true});assert.equal(r.response.status,503);assert.equal(r.calls.length,0);
r=await exercise({http:403});assert.equal(r.response.status,503);assert.equal(r.body.read_http,403);
r=await exercise({mode:'normal'});assert.equal(r.response.status,409);assert.ok(r.calls[0].url.endsWith('rpc/ozon_analytics_claim'));assert.equal(r.calls[0].options.method,'POST');assert.equal(r.calls[0].options.headers.Authorization,undefined);
console.log('PASS: modern key selection, legacy fallback, caller authentication, read-only probe, failure handling and normal claim path');
