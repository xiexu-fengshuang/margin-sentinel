"use strict";
// Optional live UI check on the repository's own schematic, using only a temporary editor copy.
const assert=require("node:assert/strict");
const {spawn}=require("node:child_process");
const {createInterface}=require("node:readline");
const {once}=require("node:events");
const {chromium}=require("playwright-core");
const {createHash}=require("node:crypto");
const fs=require("node:fs"),path=require("node:path");
const root=path.resolve(__dirname,"..");
const source=path.join(root,"cases/marginal/MarginMarginal1205033104.eprj3");
const digest=()=>fs.readdirSync(source,{recursive:true}).sort().map(n=>path.join(source,n))
  .filter(p=>fs.statSync(p).isFile()).map(p=>createHash("sha256").update(fs.readFileSync(p)).digest("hex"));

async function run(){
 const before=digest(),win=process.platform==="win32";
 if(!process.env.MARGIN_EDA_BINARY)throw Error("Set MARGIN_EDA_BINARY to a verified client before running this live test");
 const child=spawn(win?"cmd.exe":process.env.PYTHON||"python",
   win?["/d","/c","workbench.cmd","cases/marginal/MarginMarginal1205033104.eprj3","--no-browser"]:
   ["-u","-m","margin_sentinel.cli","workbench",source,"--no-browser"],
   {cwd:root,windowsHide:true,env:{...process.env,PYTHONUTF8:"1"}});
 let browser;
 try{
  child.stderr.pipe(process.stderr);
  const lines=createInterface({input:child.stdout});
  const timer=setTimeout(()=>lines.close(),180000);
  let url;
  try{for await(const line of lines)if(/^http:\/\/127\.0\.0\.1:\d+\/#/.test(line)){url=line;break}}
  finally{clearTimeout(timer);lines.close()}
  assert(url,"local service did not start");
  browser=await chromium.launch(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH,headless:true}:{channel:"chrome",headless:true});
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.on("console",msg=>{if(msg.type()==="error")errors.push(msg.text())});
  page.on("dialog",d=>d.accept());
  page.setDefaultTimeout(10000);
  await page.goto(url);
  const wait=async()=>{await page.waitForSelector("#busy",{state:"hidden"});assert(await page.locator("#problem").isHidden())};
  const click=async selector=>{await page.click(selector);await wait()};
  await page.waitForSelector("#work");
  assert.equal(await page.locator(".finding").count(),5);
  assert.equal(await page.locator(".tile.unknown b").textContent(),"5");
  const positions=[];
  for(const v of [40,52]){
   await page.fill('[data-net="VIN_40V"] .unit input',String(v));
   await click("#apply");
   const c=page.locator(".finding").filter({hasText:"C1"});
   assert.equal(await c.locator(".state").textContent(),v===40?"临界":"违规");
   if(!await c.evaluate(node=>node.open))await c.locator("summary").click();
   await c.locator(".map").click();await wait();
   await page.locator("dialog[open] #chart svg image").waitFor();
   assert.match(await page.locator("#drawing-title").textContent(),/C1/);
   const pos=await page.locator("#position").textContent();positions.push(pos);
   const xy=pos.match(/X ([\d.-]+).*Y ([\d.-]+)/);
   assert(xy);
   const pin=page.locator("#chart circle");
   assert.equal(Number(await pin.getAttribute("cx")),Number(xy[1]));
   assert.equal(Number(await pin.getAttribute("cy")),-Number(xy[2]));
   const screenshot=async name=>{
    if(process.env.MARGIN_SCREENSHOTS){
     await page.screenshot({path:path.join(process.env.MARGIN_SCREENSHOTS,name+".png")});
    }
   };
   const box=await page.locator("#chart svg").getAttribute("viewBox");
   await screenshot("c1-"+v);
   await click("#zoom");
   assert.notEqual(await page.locator("#chart svg").getAttribute("viewBox"),box);
   await screenshot("full-"+v);
   await page.setViewportSize({width:350,height:780});
   assert(await page.locator("dialog").evaluate(n=>n.scrollWidth<=n.clientWidth+1));
   await click("#close-drawing");await page.setViewportSize({width:1440,height:900});
  }
  assert.equal(positions[0],positions[1]);
  await page.click("#stop");await page.waitForSelector("#ended");
  if(child.exitCode===null)await once(child,"exit");
  assert.equal(child.exitCode,0);
  assert.deepEqual(digest(),before);assert.deepEqual(errors,[]);
  console.log("OK: EDA copy, browser import, C1 40 V critical to 52 V violation, same target",positions[0],"original unchanged");
 }finally{if(browser)await browser.close();if(child.exitCode===null)child.kill()}
}
run().catch(e=>{console.error(e);process.exitCode=1});
