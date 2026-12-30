"use strict";
// Replay the published report with the network disabled. No EDA or model needed.
const {chromium}=require("playwright-core");
const assert=require("node:assert/strict");
const path=require("node:path");
const {pathToFileURL}=require("node:url");

async function check(page,file){
  await page.goto(pathToFileURL(file).href);
  const data=JSON.parse(await page.textContent("#divider-data"));
  const button=name=>page.getByRole("button",{name,exact:true});
  const reading=()=>page.textContent("#volts");
  assert.equal(data.boards.length,4);
  assert.equal(await page.textContent("#tap"),"USB_VBUS");
  assert.equal(await reading(),"3.333333");
  await page.click("#swap");
  assert.equal(await reading(),"3.030303");
  assert.equal(await page.textContent("#rl"),"100 kΩ");
  await page.click("#swap");
  assert.equal(await reading(),"3.333333");
  await page.selectOption("#load",{label:"220 kΩ"});
  await page.selectOption("#corner","+1/-1");
  assert.equal(await page.textContent("#headroom"),"低于演示门槛 34.65 µV");
  assert.equal(await page.textContent("#drop"),"-5.0010%");
  await page.click("summary");
  assert.equal(await page.locator("#values tr").count(),5);
  for(const board of data.boards){
    await button(board.name).click();
    assert.equal(await page.textContent("#tap"),board.net);
    assert.equal(await page.locator("#cap").isVisible(),board.capacitors.length>0);
    assert.equal(await page.textContent("#cref"),board.capacitors.join(" / "));
    for(const pin of board.other_pins)assert((await page.textContent("#pins")).includes(pin.ref+"."+pin.number));
    const loads=Array.from(new Set(board.trials.map(t=>t.load_ohm))).sort((a,b)=>(a??Infinity)-(b??Infinity));
    assert.equal(loads.length,13);
    assert((await page.textContent("#objective")).includes((board.limit.minimum_ohm/1000).toFixed(3)+" kΩ"));
    assert(board.limit.minimum_ohm>board.rejected_ohm && board.limit.minimum_ohm<=board.minimum_ohm);
    assert.equal(await page.locator("#plot button").count(),loads.length);
    assert.equal(await page.locator("#corner option").count(),5);
    // Exercise all 65 combinations, including nominal and unmatched arm offsets.
    const shown=await page.evaluate(()=>{
      const byId=id=>document.getElementById(id);
      const tests=[];
      for(const corner of byId("corner").options){
        byId("corner").value=corner.value;
        byId("corner").dispatchEvent(new Event("change"));
        for(const bar of byId("plot").children){
          bar.click();
          tests.push([corner.value,+byId("load").value,byId("volts").textContent,byId("spice").textContent,
                      byId("delta").textContent,bar.getAttribute("aria-pressed")]);
        }
      }
      return tests;
    });
    assert.equal(shown.length,board.trials.length);
    for(const [corner,i,v,s,d,pressed] of shown){
      const t=board.trials.find(t=>t.corner===corner&&t.load_ohm===loads[i]);
      assert.equal(pressed,"true");
      assert.equal(v,t.mid_v.toFixed(6));
      assert.equal(s,t.spice.mid_v.toFixed(6)+" V");
      assert.equal(d,(t.mid_v===t.spice.mid_v?"0":Math.abs(t.mid_v-t.spice.mid_v).toExponential(2))+" V");
    }
    const calls=data.agent.calls.filter(c=>c.name===board.name);
    assert(calls.some(c=>c.ok&&c.load_ohm===board.minimum_ohm));
    assert(calls.some(c=>!c.ok&&c.load_ohm===board.rejected_ohm));
    const steps=page.locator("#steps button");
    assert.equal(await steps.count(),calls.length);
    for(const [i,c] of calls.entries()){
      await steps.nth(i).click();
      assert.equal(await steps.nth(i).getAttribute("aria-pressed"),"true");
      assert.equal(await page.inputValue("#corner"),"+1/-1");
      assert.equal(+await page.inputValue("#load"),loads.indexOf(c.load_ohm));
      assert.equal(await reading(),c.min_v.toFixed(6));
    }
    for(const width of [320,375,420,421,640,820,821,990,991,1440]){
      await page.setViewportSize({width,height:940});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),
             board.name+" overflow at "+width);
    }
  }
  // A run without agent records must identify itself as an exhaustive sweep.
  const source=await require("node:fs/promises").readFile(file,"utf8");
  const noAgent=source.replace(/(<script id="divider-data"[^>]*>)[\s\S]*?(<\/script>)/,
    (_,start,end)=>start+JSON.stringify({...data,agent:null}).replaceAll("<","\\u003c")+end);
  await page.goto("about:blank");
  await page.setContent(noAgent);
  assert.match(await page.textContent("#searchTitle"),/穷举/);
  assert.equal(await page.locator("#steps button").count(),2);
  await page.locator("#steps button").last().click();
  assert.equal(await page.inputValue("#corner"),"+1/-1");
}

(async()=>{
  const browser=await chromium.launch(process.env.CHROME_PATH?
    {executablePath:process.env.CHROME_PATH,headless:true}:{channel:"chrome",headless:true});
  try{
    const page=await browser.newPage({offline:true});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    page.on("request",r=>{if(/^https?:/.test(r.url()))errors.push(r.url());});
    page.setDefaultTimeout(5000);
    await check(page,process.argv[2]||path.join(__dirname,"..","demo","divider-lab.html"));
    assert.deepEqual(errors,[]);
    console.log("OK offline divider lab: 4 boards, 260 points, agent trace, fallback, 320–1440 px");
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
