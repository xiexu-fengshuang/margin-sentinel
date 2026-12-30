"use strict";
// Load the two published files offline. No installed package, editor or model required.
const {chromium}=require("playwright-core");
const assert=require("node:assert/strict");
const path=require("node:path");
const fs=require("node:fs");
const {pathToFileURL}=require("node:url");

const widths=[320,390,640,641,768,995,996,1160,1440];
const errors=[];
async function download(page){
  const event=page.waitForEvent("download");
  await page.click("#export");
  const file=await event;
  assert.match(file.suggestedFilename(),/^study-[a-f0-9]{10}-\d+\.json$/);
  const chunks=[];
  for await(const chunk of await file.createReadStream())chunks.push(chunk);
  return JSON.parse(Buffer.concat(chunks).toString("utf8"));
}
async function fit(page){
  for(const width of widths){
    await page.setViewportSize({width,height:940});
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"page overflow at "+width);
  }
}
async function visit(page,name,minimum,critical){
  const url=pathToFileURL(path.join(__dirname,"..","demo",name)).href;
  await page.goto(url);
  const data=JSON.parse(await page.textContent("#options-data"));
  const {choices,refs,plan,winners}=data;
  assert.equal(choices.length,8);
  assert.deepEqual(refs,["C1","D1","R1"]);
  assert.deepEqual(choices[winners.clear[0]].refs,minimum);
  assert.deepEqual(choices[winners.pass[0]].refs,refs);
  const checked=()=>page.locator(".part:has(input:checked) b").allTextContents();
  const counts=()=>page.locator("#counts b").allTextContents();
  assert.deepEqual(await checked(),minimum);
  assert.deepEqual(await counts(),["0",String(critical),"0",String(9-critical)]);
  assert.match(await page.textContent("#clear"),new RegExp(minimum.length+" 个"));
  assert.match(await page.textContent("#pass"),/3 个/);
  assert.match(await page.textContent(".part:has(input:checked) small"),/撤回此项.*1 项违规/);
  assert.equal(await page.locator("#rows tr").count(),9);
  await fit(page);
  await page.selectOption("#filter","risk");
  assert.equal(await page.locator("#rows tr").count(),critical);
  await page.selectOption("#filter","diff");
  assert.equal(await page.locator("#rows tr").count(),minimum.length);
  await page.click("#original");
  assert(await page.isVisible("#empty"));
  await page.selectOption("#filter","all");
  await page.click("#pass");
  assert.deepEqual(await counts(),["0","0","0","9"]);
  await page.click("#clear");
  assert.deepEqual(await checked(),minimum);
  await page.click("#all");
  assert.deepEqual(await checked(),refs);
  // Verify every proposed one-part edit against its displayed forecast.
  for(const [i,choice] of choices.entries()){
    await page.selectOption("#combos",String(i));
    assert.deepEqual(await checked(),choice.refs);
    assert.deepEqual(await counts(),["violation","critical","unknown","pass"].map(k=>String(choice.counts[k])));
    const visible=await page.locator("#rows tr").evaluateAll(rows=>rows.map(r=>[
      r.cells[0].firstChild.textContent,r.cells[0].lastChild.textContent,
      ...[1,2].map(i=>r.cells[i].querySelector("b").textContent),r.cells[3].firstChild.textContent
    ]));
    const byId=new Map(choice.rows.map(r=>[r.id,r]));
    assert.deepEqual(visible,choices[0].rows.map(r=>[
      r.designator,r.rule_label,r.ratio_text,byId.get(r.id).ratio_text,byId.get(r.id).condition
    ]));
    const {candidate,...expected}=plan;
    if(i)expected.candidate=Object.fromEntries(choice.refs.map(ref=>[ref,candidate[ref]]));
    assert.deepEqual(await download(page),expected);
    for(const [j,ref] of refs.entries()){
      const label=page.locator(".part").nth(j);
      const hint=await label.locator("small").innerText();
      await label.click();
      assert.deepEqual(await checked(),refs.filter(r=>choice.refs.includes(r)!==(ref===r)));
      const [v,c]=await counts();
      if(+v)assert(hint.includes(v+" 项违规"));
      if(+c)assert(hint.includes(c+" 项临界"));
      if(!+v&&!+c)assert(hint.includes("全部通过"));
      await label.click();
    }
  }
  await page.goto(url+"#original");
  await page.waitForFunction(()=>!document.querySelector(".part input:checked"));
  await page.goto(url+"#pass");
  await page.waitForFunction(()=>document.querySelectorAll(".part input:checked").length===3);
  return data;
}

async function edgeCases(page,data){
  // Deliberately constructed display fixtures, never persisted as measurements.
  const template=fs.readFileSync(path.join(__dirname,"..","demo","options.html"),"utf8");
  async function render(){
    await page.goto("about:blank");
    await page.setContent(template.replace(/(<script id="options-data"[^>]*>)[\s\S]*?<\/script>/,
      (_,tag)=>tag+JSON.stringify(data).replace(/</g,"\\u003c")+"</script>"));
  }
  const payload="</script><img src=x onerror=alert(1)>";
  data.warnings=[payload];
  data.project=payload;
  data.choices[0].rows[0].designator=payload;
  data.choices[0].rows[0].unknown_in=[payload];
  data.choices[0].unresolved=1;
  data.winners={clear:[],pass:[]};
  await render();
  assert.equal(await page.textContent("#alerts"),payload);
  assert.equal(await page.textContent("#project"),payload);
  assert.equal(await page.locator("img").count(),0);
  assert(await page.isDisabled("#clear")&&await page.isDisabled("#pass"));
  assert.match(await page.textContent("#unresolved"),/1 项存在缺失/);
  assert((await page.textContent("#rows")).includes(payload));
  assert(!(await page.textContent("body")).includes("NaN"));
  await fit(page);
  data.choices[0]={...data.choices.at(-1),refs:[]};
  data.winners={clear:[0],pass:[0]};
  await render();
  assert.equal(await page.getAttribute("#clear","aria-pressed"),"true");
  assert.match(await page.textContent("#clear"),/0 个/);
  assert.match(await page.textContent("#assessment"),/均通过/);
  assert(!(await page.isVisible("#unresolved")));

  // Tied plans, pagination and hostile designator names use the generic UI too.
  const alias="__proto__";
  data.refs[0]=alias;
  data.plan.candidate=Object.fromEntries([[alias,data.plan.candidate.C1],["R1",data.plan.candidate.R1],
    ["D1",data.plan.candidate.D1]]);
  for(const c of data.choices){
    c.refs=c.refs.map(ref=>ref==="C1"?alias:ref);
    c.rows=c.rows.concat(c.rows.map(r=>({...r,id:r.id+"-copy"})));
    c.counts=Object.fromEntries(Object.entries(c.counts).map(([k,v])=>[k,v*2]));
  }
  data.winners={clear:[1,2],pass:[]};
  await render();
  assert.match(await page.textContent("#clear"),/2 组并列/);
  assert.equal(await page.inputValue("#combos"),"1");
  assert.deepEqual(Object.keys((await download(page)).candidate),[alias]);
  await page.selectOption("#combos","2");
  assert.equal(await page.getAttribute("#clear","aria-pressed"),"true");
  await page.click("#original");
  assert.equal(await page.locator("#rows tr").count(),14);
  await page.click("#next");
  assert.equal(await page.locator("#rows tr").count(),4);
  await page.click("#prev");
  assert.equal(await page.locator("#rows tr").count(),14);
}
(async()=>{
  const browser=await chromium.launch(process.env.CHROME_PATH?
    {executablePath:process.env.CHROME_PATH,headless:true}:{channel:"chrome",headless:true});
  try{
    const page=await browser.newPage({acceptDownloads:true,offline:true});
    page.on("pageerror",e=>errors.push(e.message));
    page.on("request",r=>{if(/^https?:/.test(r.url()))errors.push(r.url())});
    page.setDefaultTimeout(4500);
    const data=await visit(page,"options.html",["C1","R1"],1);
    await visit(page,"options-corners.html",["R1"],2);
    await edgeCases(page,data);
    assert.deepEqual(errors,[]);
    console.log("OK: 16 subsets and downloads, 48 one-part forecasts, 9 widths, unknown and zero-change cases.");
  }finally{
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1});
