"use strict";
// Exercise real file inputs, the voltage editor, pagination and download controls.
// Consume the ephemeral URL over stdin; never print paths or engineering data.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {chromium} = require("playwright-core");

async function run() {
  const {url,netlist,bom,net,volts,expected,output} = JSON.parse(fs.readFileSync(0,"utf8"));
  const origin = new URL(url).origin;
  const browser = await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
  try {
    const page = await browser.newPage({viewport:{width:1440,height:920},acceptDownloads:true});
    let failed=false;
    page.on("pageerror",()=>{failed=true});
    page.on("request",req=>{if (new URL(req.url()).origin!==origin)failed=true});
    page.setDefaultTimeout(30000);
    const click = selector=>page.locator(selector).click();
    const wait = async()=>{
      await page.locator("#busy").waitFor({state:"hidden"});
      assert(await page.locator("#problem").isHidden(),"unexpected workbench error");
    };
    const verify = async phase=>{
      const rows=expected[phase];
      let index=0;
      while(true) {
        const data=await page.locator(".finding").evaluateAll(items=>items.map(item=>[
          item.querySelector(".part").textContent,item.querySelector(".row-label").textContent,
          item.querySelector(".state").textContent,item.querySelector(".measure").textContent,
          item.querySelector(".limit").textContent,item.querySelector(".ratio")?.textContent||null]));
        assert(data.length>0,"missing DOM rows");
        for(const row of data){
          if(JSON.stringify(row)!==JSON.stringify(rows[index]))throw Error("DOM differs at "+phase+" #"+index);
          index++;
        }
        if(index===rows.length)break;
        if(index>rows.length)throw Error("unexpected rows");
        await click("#pages button:last-of-type");
      }
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"overflow");
      return index;
    };
    await page.goto(url);
    await page.setInputFiles("#netlist",netlist);
    await page.setInputFiles("#bom",bom);
    await click("#scan");await wait();
    const before=await verify("before");
    await page.fill("#net-search",net);
    await page.getByRole("textbox",{name:net+" 电压 V",exact:true}).fill(String(volts));
    await click("#apply");await wait();
    const after=await verify("after");
    const download=page.waitForEvent("download");
    await click('[data-download="bundle"]');
    await (await download).saveAs(path.resolve(output));
    await wait();
    assert(!failed,"page exception or external request");
    console.log(JSON.stringify({browser:browser.version(),before,after}));
  }finally{await browser.close()}
}
run().catch(()=>{console.error("Browser verification failed. No board details logged.");process.exitCode=1});
