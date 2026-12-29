"use strict";
// Run this against the local release or an extracted offline kit using a browser with H.264.
const assert=require("node:assert/strict");
const fs=require("node:fs"), path=require("node:path");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright-core");
const root=path.resolve(process.argv[2]||".");
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH,headless:true});
 try{
  const page=await browser.newPage({offline:true});
  const issues=[];
  page.on("pageerror",e=>issues.push(e.message));
  page.on("request",req=>{if(/^https?:/.test(req.url()))issues.push(req.url())});
  const url=pathToFileURL(path.join(root,"index.html")).href;
  await page.goto(url);
  const v=page.locator("video");
  // Use the rendered axis (the plot moves below the video on narrow screens).
  async function position(view,volts){
    const chart=view.locator("#power-plot");
    await chart.scrollIntoViewIfNeeded();
    return chart.evaluate((svg,v)=>{
      const p=new DOMPoint(38+(v-45)*42.5,75).matrixTransform(svg.getScreenCTM());
      return [Math.round(p.x),Math.round(p.y)];
    },volts);
  }
  for(const width of [320,375,430,640,768,959,960,1080,1280,1440]){
    await page.setViewportSize({width,height:900});
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),"overflow "+width);
    assert.equal(await page.locator("#theater").isVisible(),width>=960);
    assert(await page.locator("#begin").isVisible());
    const a=await v.boundingBox(),b=await page.locator("#begin").boundingBox();
    assert(Math.abs(a.width-b.width)<1&&Math.abs(a.height-b.height)<1);
    const slider=page.locator("#rail-trial");
    await page.mouse.move(...await position(page,45));
    await page.mouse.down();
    assert.equal(await slider.inputValue(),"45");
    await page.mouse.move(...await position(page,48.7),{steps:4});
    await page.mouse.up();
    assert.equal(await slider.inputValue(),"48.7");
    assert.equal(await page.locator("#power-level").textContent(),"临界");
    await page.keyboard.press("ArrowRight");
    assert.equal(await slider.inputValue(),"48.8");
    assert.equal(await page.locator("#power-level").textContent(),"违规");
  }
  const phone=await browser.newPage({viewport:{width:375,height:812},offline:true,hasTouch:true,isMobile:true});
  phone.on("pageerror",e=>issues.push(e.message));
  await phone.goto(url);
  for(const value of [48,49,53]){
    await phone.touchscreen.tap(...await position(phone,value));
    assert.equal(await phone.locator("#rail-trial").inputValue(),String(value));
    assert.equal(await phone.locator("#watts").textContent(),(value*value/9.5).toFixed(1)+" mW");
  }
  await phone.close();
  console.log("OK: voltage curve drag, keyboard boundary crossing and touch selection.");
  let total=0,chapters=0;
  for(const [key,file,duration] of [["contest","contest",120],["main","walkthrough",110],["agent","agent",54]]){
    await page.click('[data-film="'+key+'"]');
    await page.waitForFunction(d=>document.querySelector("video").duration===d,duration);
    assert(await page.locator("#begin").isVisible());
    assert.equal(await v.evaluate(v=>v.controls),false);
    await page.click("#begin");
    await page.waitForFunction(()=>{const v=document.querySelector("video");return v.controls&&!v.paused&&v.currentTime>0;});
    assert.equal(await v.evaluate(v=>v.videoWidth),1920);
    if(key==="contest"){
      assert(await v.evaluate(v=>!v.muted&&!v.defaultMuted&&v.volume>0&&!v.autoplay));
      await page.waitForFunction(()=>document.querySelector("video").webkitAudioDecodedByteCount>0,null,{timeout:6000});
      const normal=await v.boundingBox();
      await page.click("#theater");
      assert((await v.boundingBox()).width>normal.width);
      await page.keyboard.press("Escape");
      assert.equal((await v.boundingBox()).width,normal.width);
      assert.equal(await v.evaluate(v=>v.paused),false);
    }
    const cues=fs.readFileSync(path.join(root,"demo",file+".srt"),"utf8").trim().split(/\r?\n\r?\n/);
    const positions=cues.map(s=>{
      const [,at,line]=s.split(/\r?\n/);
      const [h,m,sec]=at.slice(0,8).split(":").map(Number);
      return [h*3600+m*60+sec,line];
    });
    const checked=await page.evaluate(async times=>{
      const q=s=>document.querySelector(s), v=q("video"), details=q(".read");
      details.open=true;
      const markers=Array.from(document.querySelectorAll(".segments:not([hidden]) button"));
      async function seek(button,at,text){
        button.click(); v.pause();
        if(v.seeking)await new Promise((resolve,reject)=>{
          const id=setTimeout(()=>reject(Error("Seek timeout "+at)),7000);
          v.addEventListener("seeked",()=>{clearTimeout(id);resolve()},{once:true});
        });
        if(v.error||Math.abs(v.currentTime-at)>.15||q("#caption").textContent!==text||
           button.getAttribute("aria-current")!=="true")throw Error("Seek mismatch "+at);
      }
      for(const b of markers){
        const at=Number(b.dataset.at);
        await seek(b,at,times.find(([s])=>s===at)[1]);
      }
      const buttons=document.querySelectorAll("[data-lines]:not([hidden]) button");
      for(const [i,[s,line]] of times.entries())await seek(buttons[i],s,line);
      if(buttons.length!==times.length)throw Error("Transcript length");
      details.open=false;
      return markers.length;
    },positions);
    chapters+=checked;total+=cues.length;
    if(key==="contest")await v.evaluate(v=>{v.muted=true;});
  }
  await page.click('[data-film="contest"]');
  await page.waitForFunction(()=>document.querySelector("video").duration===120);
  assert(await v.evaluate(v=>v.muted&&v.paused),"Switching films should respect the viewer's mute setting");
  // Every different scene opens a real local document or an in-page action.
  const seen=new Set();
  for(const key of ["contest","agent","main"]) {
    await page.click('[data-film="'+key+'"]');
    await page.waitForFunction(()=>document.querySelector("video").readyState>=1);
    for(const button of await page.locator('[data-lines="'+key+'"] button').all()) {
      await button.evaluate(b=>{b.click();document.querySelector("video").pause()});
      const link=page.locator("#replay"),target=await link.getAttribute("href");
      assert(await link.isVisible());
      if(target.startsWith("#")){
        assert.equal(await page.locator(target).count(),1);
        continue;
      }
      const [file,hash]=target.split("#");
      assert(file.startsWith("demo/")&&fs.existsSync(path.join(root,file)),target);
      if(seen.has(target))continue;
      seen.add(target);
      const at=await v.evaluate(v=>v.currentTime);
      await link.click();
      const body=page.frameLocator("#inspect iframe");
      await body.locator("body").waitFor({timeout:5000});
      assert(await body.locator("body").evaluate(el=>el.innerText.length>50),target);
      assert.equal(await v.evaluate(v=>v.paused),true);
      if(file.endsWith("agent.html")&&hash){
        if(hash==="method")assert(await body.locator("#method").evaluate(el=>el.open));
        else {
          const [key,net]=hash.split("/");
          assert.equal(await body.locator("nav [aria-current=step]").getAttribute("data-key"),key);
          if(net)assert.equal(await body.locator(".probe[aria-pressed=true]").getAttribute("data-net"),net);
        }
      }
      if(file.endsWith("marginal.study.html")){
        assert.equal(await body.locator("#evidence .ratio").textContent(),"104.0%");
        await body.locator('[data-mode="candidate"]').click();
        assert.equal(await body.locator("#evidence .ratio").textContent(),"65.0%");
        await body.locator("#schematic button").click();
        await body.locator("svg.wide").evaluate(svg=>new Promise(resolve=>{
          function next(){if(!svg.style.height)resolve();else requestAnimationFrame(next)}
          next();
        }));
        await body.locator('[data-ref="R1"]').click();
        assert.equal(await body.locator("#evidence .ratio").textContent(),"69.3%");
      }
      await page.click("#back");
      await page.waitForSelector("#inspect iframe",{state:"detached"});
      assert(Math.abs(await v.evaluate(v=>v.currentTime)-at)<.16);
    }
  }
  await page.click('[data-film="contest"]');
  await page.waitForFunction(()=>document.querySelector("video").duration===120);
  for(const width of [320,1440]){
    await page.setViewportSize({width,height:800});
    await page.click('[data-chapters="contest"] [data-at="26"]');
    await page.waitForFunction(()=>{const v=document.querySelector("video");return v.currentTime>26&&!v.paused});
    await page.click("#replay");
    const at=await v.evaluate(v=>v.currentTime);
    assert(at>=26&&at<32&&await v.evaluate(v=>v.paused&&v.muted));
    const report=page.frameLocator("#inspect iframe");
    await report.locator("#schematic button").waitFor();
    assert(await page.locator("#inspect").evaluate(el=>el.scrollWidth<=el.clientWidth+1));
    assert(await report.locator('#matrix .cell[aria-pressed=true]').evaluate(el=>{
      const cell=el.getBoundingClientRect(),scroll=el.closest(".scroll").getBoundingClientRect();
      return cell.right<=scroll.right&&cell.left>=document.querySelector("#matrix th").getBoundingClientRect().right;
    }),"Selected reading should be visible even on a narrow display");
    // Escape works after focus has crossed the opaque frame boundary, too.
    if(width===320)await report.locator("#schematic button").click();
    await page.keyboard.press("Escape");
    await page.waitForSelector("#inspect iframe",{state:"detached"});
    assert(await v.evaluate(v=>v.paused));
    await page.click("#replay");
    await page.click("#resume");
    await page.waitForFunction(t=>{const v=document.querySelector("video");return v.currentTime>t&&!v.paused&&v.muted},at);
    await v.evaluate(v=>v.pause());
  }
  console.log("OK: "+seen.size+" distinct report links, actual C1 / R1 interaction and paused or resumed playback on two widths.");
  assert.deepEqual([total,chapters,issues],[53,23,[]]);
  console.log("OK: offline H.264 / AAC, mute retained, ten widths, first play, wide mode, Escape, 23 chapters and 53 cues.");
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
