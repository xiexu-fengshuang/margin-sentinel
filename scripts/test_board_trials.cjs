// Called only by trial_reference.verify_board on this project's generated HTML.
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const {JSDOM,VirtualConsole}=require("jsdom");
const {html,vectors}=JSON.parse(fs.readFileSync(0,"utf8"));
const errors=[];
const log=new VirtualConsole();
log.on("jsdomError",e=>errors.push(e.message));
const view=new JSDOM(html,{runScripts:"dangerously",virtualConsole:log});
try{
  const doc=view.window.document;
  const q=selector=>doc.querySelector(selector);
  const raw=q("#payload").textContent;
  const payload=JSON.parse(raw);
  const pairs=payload.pairs;
  assert.equal(pairs.length,vectors.length);
  q("nav button").click();
  const buttons=doc.querySelectorAll("#entries button");
  assert.equal(buttons.length,pairs.length);
  let inputs=0,checks=0,comparisons=0;
  for(let i=0;i<pairs.length;i++){
    buttons[i].click();
    const group=pairs[i].constraints;
    const left=q("#trial-0"),right=q("#trial-1"),list=q("#trial-list");
    const nodes=q("#trial-nodes"),direct=q("#trial-direct");
    checks+=group.length;
    for(const [hi,lo,levels] of vectors[i]){
      nodes.click();
      left.value=hi;right.value=lo;left.oninput();
      inputs++;
      for(const mode of ["nodes","magnitude"]){
        if(mode==="magnitude")direct.click();
        assert.equal(list.children.length,group.length);
        for(let j=0;j<group.length;j++){
          const el=list.children[j];
          assert.ok(el.dataset.check===group[j].id,"wrong source check");
          assert.equal(el.dataset.level,levels[j],"pair "+i+", row "+j+" ("+mode+")");
          comparisons++;
        }
      }
    }
  }
  assert.deepEqual(errors,[]);
  assert.ok(q("#payload").textContent===raw,"original review mutated");
  process.stdout.write(JSON.stringify({pairs:pairs.length,checks,inputs,comparisons}));
}finally{view.window.close()}
