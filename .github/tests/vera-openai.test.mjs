import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFile} from 'node:fs/promises';
import test from 'node:test';

const require = createRequire(import.meta.url);
const {Miniflare} = require('miniflare');
const source = await readFile(new URL('../../cloudflare-worker/worker.js',import.meta.url),'utf8');
const input = {model:'gpt-5.6-terra',store:false,input:'Synthetic test',max_output_tokens:30};
const origin = 'https://phill55188-ops.github.io';

test('private named RPC, fixed provider boundary and unchanged public HTTP', async () => {
  const calls = [];
  let status = 200;
  const mf = new Miniflare({workers:[
    {name:'fixture-caller',modules:true,compatibilityDate:'2026-05-15',
      script:`export default {async fetch(req,env){
        const data=await req.json();
        if(new URL(req.url).pathname==='/public'){
          return env.PUBLIC.fetch(new Request(data.url,data.options));
        }
        if(data.health)return Response.json(await env.RELAY.modelHealth(data.health));
        return Response.json(await env.RELAY.responses(data));
      }}`,
      serviceBindings:{PUBLIC:'signalbrief',RELAY:{name:'signalbrief',entrypoint:'VeraOpenAI'}}},
    {name:'signalbrief',modules:true,compatibilityDate:'2026-05-15',script:source,
      bindings:{OPENAI_API_KEY:'synthetic-test-key',SIGNALBRIEF_ACCESS_TOKEN:'synthetic-owner'},
      outboundService:async request=>{
        if(request.method==='GET'){
          assert.equal(request.url,'https://api.openai.com/v1/models/gpt-5.6-terra');
          assert.equal(request.headers.get('authorization'),'Bearer synthetic-test-key');
          calls.push({health:true});
          return Response.json(status!==200?{error:{message:'synthetic-upstream-error'}}:
            {id:'gpt-5.6-terra',object:'model',owned_by:'openai'},{status});
        }
        assert.equal(request.url,'https://api.openai.com/v1/responses');
        assert.equal(request.method,'POST');
        assert.equal(request.headers.get('authorization'),'Bearer synthetic-test-key');
        calls.push(await request.json());
        return Response.json(status!==200?{error:{message:'synthetic-upstream-error'}}:
          {id:'resp_fixture',model:'gpt-5.6-terra-2026-12-01',status:'completed',output:[{type:'message',content:[
            {type:'output_text',text:'Synthetic answer',annotations:[]},
          ]}]},{status});
      }},
  ]});
  try {
    const sourceWorker={fetch:(url,options={})=>mf.dispatchFetch('https://caller.invalid/public',{method:'POST',body:JSON.stringify({url,options})})};
    const privateCall=async body=>(await mf.dispatchFetch('https://caller.invalid/',{
      method:'POST',body:JSON.stringify(body),
    })).json();
    const privateHealth=async health=>(await mf.dispatchFetch('https://caller.invalid/',{
      method:'POST',body:JSON.stringify({health}),
    })).json();
    assert.equal((await sourceWorker.fetch('https://public.invalid/health')).status,401);
    const browser={origin,'X-SignalBrief-Access':'synthetic-owner'};
    const healthy=await sourceWorker.fetch('https://public.invalid/health',{headers:browser});
    assert.equal(healthy.status,200,(await healthy.clone().text()).slice(0,250));
    assert.equal((await healthy.json()).model,input.model);
    assert.equal((await sourceWorker.fetch('https://public.invalid/api/analyze',{method:'OPTIONS',headers:{origin}})).status,204);
    assert.equal((await sourceWorker.fetch('https://public.invalid/health',{headers:{...browser,origin:'https://other.invalid'}})).status,403);
    for(const route of ['/responses','/api/responses','/VeraOpenAI/responses','/model-health']){
      assert.equal((await sourceWorker.fetch('https://public.invalid'+route,{method:'POST',headers:browser})).status,404);
    }
    assert.deepEqual(await privateHealth({probe:'wrong'}),{status:400,model:null});
    assert.deepEqual(await privateHealth({probe:'vera-model-health-v1'}),{status:200,model:'gpt-5.6-terra'});
    for(const change of [{model:'unapproved'},{store:true},{max_output_tokens:6001},{instructions:''},{extra_headers:{}},
      {tools:[{type:'computer_use_preview'}]},{tool_choice:{type:'web_search'}},{input:[{role:'user',content:[{type:'input_image',image_url:'https://external.invalid/image',detail:'auto'}]}]}]){
      assert.deepEqual(await privateCall({...input,...change}),{status:400,body:null});
    }
    assert.equal(calls.length,1);
    const result=await privateCall({...input,text:{format:{type:'json_object'}}});
    assert.equal(result.status,200);assert.equal(result.body.id,'resp_fixture');
    assert.equal(result.body.output[0].content[0].text,'Synthetic answer');
    const research=await privateCall({...input,input:[{role:'user',content:[{type:'input_text',text:'Synthetic search'}]}],
      tools:[{type:'web_search'}],tool_choice:{type:'web_search'}});
    assert.equal(research.status,200);assert.equal(calls.at(-1).max_tool_calls,5);
    for(const [route,packet] of [
      ['/api/analyze',{system:'Synthetic instruction.',payload:'Synthetic context.'}],
      ['/api/followup',{question:'Synthetic question?',section:{title:'Test',text:'Synthetic context.'}}],
    ]) {
      const publicReply=await sourceWorker.fetch('https://public.invalid'+route,{method:'POST',
        headers:{...browser,'content-type':'application/json'},body:JSON.stringify(packet)});
      assert.equal(publicReply.status,200);
      const answer=await publicReply.json();
      assert.equal(answer.text,'Synthetic answer');assert.equal(answer.response_id,'resp_fixture');
    }
    status=429;
    assert.deepEqual(await privateCall(input),{status:429,body:null});
    status=302;
    assert.deepEqual(await privateCall(input),{status:502,body:null});
    assert.equal(calls.length,7);
  } finally {await mf.dispose();}
});
