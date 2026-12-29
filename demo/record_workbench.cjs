"use strict";
// Capture only the bundled synthetic practice board in a fresh browser profile.
// Frames are held for reading. The caption and pointer are presentation overlays.
const {chromium}=require("playwright-core");
const {spawn,execFileSync}=require("node:child_process");
const {once}=require("node:events");
const {createInterface}=require("node:readline");
const path=require("node:path"),fs=require("node:fs"),assert=require("node:assert/strict");
const cwd=path.resolve(__dirname,"..");
const py=process.env.PYTHON||"python";
const opts={windowsHide:true,env:{...process.env,PYTHONUTF8:"1"},cwd};
const out=path.join(cwd,"demo/out/bench-capture");
const film=path.join(cwd,"demo/workbench.gif");
const ff=process.env.FFMPEG||execFileSync(py,["-c","import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"],opts).toString().trim();
const scenes=[
  ["#sample","导入网表，或从内置练习开始",10],
  ['[data-v="48"]',"电压未知时，7 项检查全部保留待确认",10],
  ['[data-v="49"]',"48 V　·　9.5 kΩ 的 R1 功率占用 97.0%，接近上限",13],
  ['[data-v="52"]',"49 V　·　提高 1 V，R1 功率占用升至 101.1%",14],
  ['[data-download="bundle"]',"52 V　·　中点不可能同时高于 27 V、低于 25 V",16],
  [null,"下载复验包，保留初审、补录依据和复算结果",10],
];
async function render(){
  fs.mkdirSync(out,{recursive:true});
  const child=spawn(py,["-u","-m","margin_sentinel.cli","workbench","--no-browser"],opts);
  child.stderr.pipe(process.stderr);
  let browser;
  try{
    const lines=createInterface({input:child.stdout});
    const timer=setTimeout(()=>lines.close(),15000);
    let url;
    try{for await(const line of lines)if(/^http:\/\/127\.0\.0\.1:\d+\/#/.test(line)){url=line;break}}
    finally{clearTimeout(timer);lines.close()}
    assert(url,"workbench did not start");
    browser=await chromium.launch(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH,headless:true}:{channel:"chrome",headless:true});
    const page=await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true,reducedMotion:"reduce"});
    page.on("dialog",d=>d.accept());
    await page.goto(url);await page.waitForSelector("#start");
    await page.evaluate(()=>{
      const bar=document.createElement("div");bar.id="record-caption";
      bar.style.cssText="position:fixed;z-index:50;bottom:0;left:0;width:100%;height:82px;display:flex;align-items:center;gap:24px;padding:0 46px;background:#102828;color:#ffffff;pointer-events:none;font-size:28px;font-weight:600;border-top:2px solid #086654";
      const tag=document.createElement("span");tag.style.cssText="color:#a8e6cf;font:700 23px Consolas,monospace";
      const words=document.createElement("span");
      const note=document.createElement("span");note.textContent="合成电路  /  假设电压";note.style.cssText="margin-left:auto;color:#c2d7d1;font-size:19px;font-weight:400";
      bar.append(tag,words,note);document.body.append(bar);
      const ring=document.createElement("div");ring.id="pointer";
      ring.style.cssText="position:fixed;pointer-events:none;z-index:49;border:4px solid #086654;border-radius:7px;box-shadow:0 0 0 2px white";
      document.body.append(ring);
    });
    let count=0;
    for(const [i,[selector,title,hold]] of scenes.entries()){
      await page.locator("#busy").waitFor({state:"hidden"});
      assert(await page.locator("#problem").isHidden());
      if(i===1)assert.equal(await page.locator(".tile.unknown b").textContent(),"7");
      if(i===2||i===3)assert.equal(await page.locator(".finding .ratio").first().textContent(),i===2?"97.0%":"101.1%");
      if(i>=4)assert.match(await page.locator("#conflicts").textContent(),/27 V.*25 V/);
      await page.mouse.move(0,0);
      await page.evaluate(({i,title})=>{
        const bar=document.getElementById("record-caption");
        bar.children[0].textContent="0"+(i+1)+" / 06";bar.children[1].textContent=title;
        document.getElementById("pointer").hidden=true;
        scrollTo(0,0);
        return new Promise(done=>setTimeout(done,200));
      },{i,title});
      async function take(n){
        const frame=await page.screenshot();
        for(let j=0;j<n;j++)fs.writeFileSync(path.join(out,"f"+String(count++).padStart(3,"0")+".png"),frame);
      }
      await take(hold-3);
      if(selector){
        await page.locator(selector).evaluate(el=>{
          const r=el.getBoundingClientRect(),ring=document.getElementById("pointer");
          if(r.bottom>innerHeight-84)throw Error("caption overlaps action");
          Object.assign(ring.style,{left:r.left-6+"px",top:r.top-6+"px",width:r.width+12+"px",height:r.height+12+"px"});
          ring.hidden=false;
        });
        await take(3);
        const saving=i===4?page.waitForEvent("download"):null;
        await page.click(selector);
        if(saving){
          const file=await saving;
          assert(!await file.failure());await file.delete();
        }
      }else await take(3);
    }
    await page.click("#stop");await page.waitForSelector("#ended");
    if(child.exitCode===null)await once(child,"exit");
    assert.equal(child.exitCode,0);
    const filter="scale=1152:-1:flags=lanczos,split[s0][s1];[s0]palettegen=stats_mode=full[p];[s1][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle";
    const candidate=path.join(out,"workbench.gif");
    execFileSync(ff,["-hide_banner","-loglevel","error","-y","-framerate","4","-i",path.join(out,"f%03d.png"),"-frames:v",String(count),"-filter_complex",filter,"-loop","0",candidate],opts);
    execFileSync(ff,["-v","error","-xerror","-i",candidate,"-f","null","-"],opts);
    assert(fs.statSync(candidate).size<2*1024*1024);
    fs.copyFileSync(candidate,film);
    console.log("OK: "+count+" frames, "+count/4+" s, "+fs.statSync(film).size+" bytes");
  }finally{if(browser)await browser.close();if(child.exitCode===null)child.kill()}
}
render().catch(err=>{console.error(err);process.exitCode=1});
