"use strict";
const {chromium}=require("playwright-core");
const assert=require("node:assert/strict"),path=require("node:path"),{pathToFileURL}=require("node:url");
(async()=>{
 const browser=await chromium.launch(process.env.CHROME_PATH?
    {executablePath:process.env.CHROME_PATH,headless:true}:{channel:"chrome",headless:true});
 try{
  const p=await browser.newPage({offline:true});
  const errors=[];
  p.on("pageerror",e=>errors.push(e.message));
  p.on("request",r=>{if(/^https?:/.test(r.url()))errors.push(r.url());});
  p.setDefaultTimeout(5000);
  const url=pathToFileURL(path.resolve(process.argv[2]||"demo/lab-notes.html")).href;
  const fit=async()=>{
   for(const width of [320,390,768,1024,1440]){
    await p.setViewportSize({width,height:860});
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"width "+width);
   }
  };
  await p.goto(url);
  assert.equal(await p.textContent("#capUse"),"79.37%");
  await p.click("#rise");await p.waitForSelector('#rise[aria-pressed=true]');
  assert.equal(await p.textContent("#capUse"),"83.33%");
  assert.match(await p.textContent("#refs"),/PCT23/);
  await p.click("#x86");await p.waitForSelector('#x86[aria-pressed=true]');
  assert.match(await p.textContent("#changed"),/11 颗中有 2 颗/);
  await p.click("#cap summary");await fit();
  await p.goto(url+"#step-4");
  await p.click("#run summary");
  const input=JSON.parse(await p.textContent("#record"));
  assert.equal(input.record.calls.length,8);
  for(const [i,c] of input.record.calls.entries()){
    await p.locator("#trace button").nth(i).click();
    await p.waitForSelector('[data-step="'+(i+1)+'"][aria-pressed=true]');
    assert.equal(await p.textContent("#minimum"),c.min_v.toFixed(6)+" V");
    assert.equal(await p.textContent("#power"),(c.nominal_w*1000).toFixed(3)+" mW");
    const rows=await p.locator("#points tr").all();
    assert.equal(rows.length,5);
    for(const [j,r] of rows.entries())
      assert.equal(await r.locator("td").nth(1).textContent(),c.spice.results[j].mid_v.toFixed(6));
  }
  await fit();
  await p.click('[data-step="5"]');await p.waitForSelector('[data-step="5"][aria-pressed=true]');
  assert.equal(await p.textContent("#factor"),"2.33 ×");
  assert.deepEqual(errors,[]);
  console.log("OK: two capacitor groups, all eight calls and 40 ngspice points, 320–1440 px");
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
