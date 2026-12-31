"use strict";
// Real Chrome, real loopback server and real downloads. No editor or model needed.
const {chromium}=require("playwright-core");
const {spawn,execFileSync}=require("node:child_process");
const {once}=require("node:events");
const {createInterface}=require("node:readline");
const {mkdtempSync,readFileSync,rmSync}=require("node:fs");
const {tmpdir}=require("node:os");
const path=require("node:path");
const assert=require("node:assert/strict");
const root=path.resolve(__dirname,"..");
const python=process.env.PYTHON||"python";
const opts={cwd:root,windowsHide:true,env:{...process.env,PYTHONUTF8:"1"}};

async function getUrl(child){
  const lines=createInterface({input:child.stdout});
  const timer=setTimeout(()=>lines.close(),15000);
  try{
    for await(const line of lines)if(/^http:\/\/127\.0\.0\.1:\d+\/#/.test(line))return line;
    throw Error("Local workbench did not start");
  }finally{clearTimeout(timer);lines.close()}
}
function replay(zip){
  const code=[
    "from pathlib import Path",
    "import json, sys, zipfile",
    "from margin_sentinel.recheck import recheck, read_review",
    "p = Path(sys.argv[1])",
    "with zipfile.ZipFile(p) as z:",
    "    assert not z.testzip() and all('/' not in n and chr(92) not in n for n in z.namelist())",
    "    z.extractall(p.parent)",
    "root = p.parent",
    "r = recheck(root/'base.study.json',root/'复验',inputs=root/'inputs.json')",
    "assert read_review(Path(r['study']['json'])) == read_review(root/'updated.study.html')",
    "assert r['summary']['by_severity']['violation'] == 2",
    "todo = json.loads((root/'pending.json').read_bytes())",
    "assert todo['review_sha256'] == r['study']['review_sha256']",
    "assert todo['unknown'] == 3 and {c['designator'] for c in todo['checks']} == {'C2','C3','C4'}",
  ].join("\n");
  execFileSync(python,["-c",code,zip],opts);
}
async function run(){
  const temp=mkdtempSync(path.join(tmpdir(),"margin-ui-"));
  const child=spawn(python,["-u","-m","margin_sentinel.cli","workbench","--no-browser"],opts);
  child.stderr.pipe(process.stderr);
  let browser;
  try{
    const url=await getUrl(child),origin=new URL(url).origin;
    browser=await chromium.launch(process.env.CHROME_PATH?
      {executablePath:process.env.CHROME_PATH,headless:true}:{channel:"chrome",headless:true});
    const page=await browser.newPage({acceptDownloads:true});
    const errors=[],external=[];
    page.on("pageerror",e=>errors.push(e.message));
    page.on("request",r=>{if(new URL(r.url()).origin!==origin)external.push(r.url())});
    page.on("dialog",d=>d.accept());
    page.setDefaultTimeout(10000);
    const find=q=>page.locator(q);
    const visible=q=>find(q).waitFor({state:"visible"});
    const click=q=>find(q).click();
    const done=async()=>{
      await find("#busy").waitFor({state:"hidden"});
      assert(await find("#problem").isHidden(),await find("#problem").textContent());
    };
    const act=async q=>{await click(q);await done()};
    const widths=[320,390,768,960,1200,1440];
    const fit=async()=>{
      for(const width of widths){
        await page.setViewportSize({width,height:860});
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"overflow at "+width);
      }
    };
    const counts=async expected=>assert.deepEqual(await find(".tile b").allTextContents(),expected.map(String));
    await page.goto(url);
    await visible("#start");await fit();
    const photo=find("#sample-image"),circuit=find("#sample-circuit");
    assert(await photo.evaluate(im=>im.complete&&im.naturalWidth>800));
    const top=(await find("#sample").boundingBox()).y;
    await click("[data-plate=diagram]");
    assert(await circuit.isVisible()&&await photo.isHidden());
    assert(Math.abs((await find("#sample").boundingBox()).y-top)<2);
    await click("[data-plate=photo]");
    assert(await photo.isVisible()&&await circuit.isHidden());
    await act("#sample");await counts([0,0,7,0]);
    await click(".tile.unknown");await visible("#todo-body");
    assert((await find("#todo-count").textContent()).includes("7 / 7 项检查"));
    await click('[data-task="coverage"]');
    assert.equal(await find(".finding").count(),6);
    assert(!(await find(".finding .part").allTextContents()).includes("C2"));
    await click("#voltage-plan .jump-rail:has-text('MID')");
    assert(await find('[data-net="MID"] .unit input').evaluate(e=>document.activeElement===e));
    await click("#best .jump-rail:has-text('BUS')");
    assert.equal(await find("#net-search").inputValue(),"BUS");
    await act('[data-v="49"]');await counts([1,2,3,1]);await fit();
    assert(await find("#active-filter").isHidden());
    assert((await find("#todo-count").textContent()).includes("3 / 7 项检查"));
    assert.equal(await find("[data-task][aria-pressed=true]").count(),0);
    assert.deepEqual(await find("#voltage-plan .jump-rail").allTextContents(),["MID","+3V3"]);
    assert.match(await find(".finding").first().textContent(),/101\.1%/);
    await page.keyboard.press("/");
    assert(await find("#search").evaluate(el=>el===document.activeElement));
    await page.keyboard.type("C1");assert.equal(await find(".finding").count(),1);
    await page.keyboard.press("Escape");assert.equal(await find(".finding").count(),7);
    await click(".tile.critical");await click("#reset-results");
    assert.equal(await find(".finding").count(),7);
    assert(await find("#active-filter").isHidden());
    await click(".tile.violation");assert.equal(await find(".finding").count(),1);
    await click(".tile.violation");await click("#changed");assert.equal(await find(".finding").count(),4);
    await click('[data-net="MID"] .rail-name');assert.equal(await find(".finding").count(),2);
    await click("#related");await act('[data-v="52"]');await counts([2,1,3,1]);
    assert.match(await find("#conflicts").textContent(),/27 V.*25 V/);
    const download=page.waitForEvent("download");
    await act('[data-download="bundle"]');
    const zip=path.join(temp,"检查.zip");
    await (await download).saveAs(zip);replay(zip);
    await act('[data-v="48"]');await counts([0,3,3,1]);
    const mid=find('[data-net="MID"] .unit input');
    await mid.fill("0x18");assert(await find("#apply").isDisabled());
    await mid.fill("1e-999");assert(await find("#apply").isDisabled());
    await mid.fill("24");assert(await find('[data-download="bundle"]').isDisabled());
    await click('[data-net="+3V3"] .proposal button');await act("#apply");await counts([0,5,0,2]);
    assert(await find("#followup").isHidden());
    await page.reload();await visible("#work");await counts([0,5,0,2]);
    await act("#undo");await counts([0,0,7,0]);
    await act("#clear");await visible("#start");
    await page.setInputFiles("#netlist",{name:"bad.enet",mimeType:"application/json",buffer:Buffer.from('{"components":{}}')});
    await click("#scan");await visible("#problem");assert(await find("#start").isVisible());
    // Drag a real .enet into the drop target and attach the UTF-16 BOM separately.
    const raw=readFileSync(path.join(root,"examples/offline/demo.enet"),"utf8");
    await page.evaluate(raw=>{
      const dataTransfer=new DataTransfer();
      dataTransfer.items.add(new File([raw],"离线.enet",{type:"application/json"}));
      document.getElementById("drop").dispatchEvent(new DragEvent("drop",{dataTransfer,bubbles:true,cancelable:true}));
    },raw);
    await page.setInputFiles("#bom",path.join(root,"examples/offline/demo_bom.csv"));
    await act("#scan");await counts([0,0,8,0]);
    assert.match(await find("#warnings").textContent(),/VIN_48V/);
    await click('[data-net="VIN_48V"] .proposal button');
    await click('[data-net="VCC_5V"] .proposal button');
    await act("#apply");await counts([2,0,3,3]);
    await click('[data-net="VIN_40V"] .proposal button');
    await act("#apply");await counts([2,1,2,3]);await act("#clear");
    // Trial assumptions must never leak into the actual review or the next file.
    await page.setInputFiles("#netlist",path.join(root,"examples/divider/bench.enet"));
    await act("#scan");
    const original=await find(".tile b").allTextContents();
    await click("#divider summary");
    await find("#divider-net").selectOption({label:"USB_VBUS"});
    assert.match(await find("#divider-pins").textContent(),/U1\.1/);
    await find("#divider-a").fill("5");
    await find("#divider-load").fill("100000");
    await find("#divider-min").fill("3");
    assert(await find("#divider-run").isDisabled());
    await find("#divider-z").check();
    await act("#divider-run");
    assert.match(await find("#divider-result").textContent(),/3\.33333.*3\.03030.*下限/);
    await fit();
    await find("#divider-load").fill("-1");
    assert(await find("#divider-run").isDisabled());
    assert.equal(await find("#divider-result").textContent(),"");
    await find("#divider-net").selectOption({label:"REF_MID"});
    assert(await find("#divider-confirm").isHidden());
    await find("#divider-a").fill("5");
    await find("#divider-b").fill("-1");
    await find("#divider-min").fill("2");
    await act("#divider-run");
    assert.match(await find("#divider-result").textContent(),/仅空载/);
    assert.deepEqual(await find(".tile b").allTextContents(),original);
    await act("#clear");
    assert.equal(await find("#divider-result").textContent(),"");
    assert.equal(await find("#divider-net option").count(),0);
    // Group comparisons use suggestions without adopting them as review inputs.
    const bankFile=path.join(root,"examples/banks/bench.enet");
    await page.setInputFiles("#netlist",bankFile);
    await act("#scan");
    const beforeBanks=await find(".tile b").allTextContents();
    await click("#banks > summary");
    assert.match(await find("#bank-count").textContent(),/2 组.*1 组可试算/);
    assert.match(await find("#bank-name").textContent(),/重点组.*\+5V_DUAL.*GND/);
    assert.match(await find("#bank-levels").textContent(),/5 V.*5\.25 V.*5\.04 V/);
    assert.match(await find("#bank-margin").textContent(),/C1.*超出.*0\.21 V.*1 颗/);
    assert.match(await find("#bank-source").textContent(),/网名建议/);
    assert.match(await find("#bank-note").textContent(),/\+5%.*假设.*不写回/);
    const bankRows=find("#bank-rows tr");
    assert.equal(await bankRows.count(),2);
    assert.match(await bankRows.first().textContent(),/C1.*6\.3 V.*通过.*临界.*83\.3/);
    assert.match(await bankRows.last().textContent(),/C2.*16 V.*通过.*通过/);
    await fit();
    await find("#bank-net").selectOption({label:"VCCCORE"});
    assert.match(await find("#bank-levels").textContent(),/待核对.*未试算.*2 V/);
    assert.equal(await find("#bank-rows progress").count(),0);
    await find("#bank-search").fill("not-found");
    assert(await find("#bank-result").isHidden());
    assert.equal(await bankRows.count(),0);
    await find("#bank-search").fill("c3");
    assert.equal(await find("#bank-net option").count(),1);
    assert.match(await find("#bank-name").textContent(),/VCCCORE/);
    await click("#bank-priority");
    await click("#bank-focus");
    const bankRail=find('[data-net="+5V_DUAL"] .unit input');
    assert(await bankRail.evaluate(e=>e===document.activeElement));
    assert.equal(await bankRail.inputValue(),"");
    assert.deepEqual(await find(".tile b").allTextContents(),beforeBanks);
    await bankRail.fill("4.5");await act("#apply");
    assert(!(await find("#banks").evaluate(e=>e.open)));
    await click("#banks > summary");
    assert.match(await find("#bank-source").textContent(),/配置或补录/);
    assert.match(await find("#bank-levels").textContent(),/4\.5 V.*4\.725 V/);
    await act("#clear");
    assert.equal(await find("#bank-net option").count(),0);
    assert.equal(await find("#bank-source").textContent(),"");
    // Long pin evidence, special names, and a group spanning two pages.
    const banks=JSON.parse(readFileSync(bankFile)),parts=banks.components;
    const unusual="</summary><img src=x onerror=alert(1)>";
    parts.cap3.pinInfoMap["1"].net=unusual;
    for(const c of [parts.cap1,parts.cap2])c.pinInfoMap["1"].net="+VCC5";
    for(let i=4;i<=11;i++){
      const copy=JSON.parse(JSON.stringify(parts.cap2));copy.props.Designator="C"+i;
      parts["cap"+i]=copy;
    }
    const pinInfoMap={};
    for(let i=1;i<=43;i++)pinInfoMap[i]={number:String(i),name:"VCC5V",net:"+VCC5"};
    parts.chip={props:{Designator:"U8",Type:"IC"},pinInfoMap};
    await page.setInputFiles("#netlist",{name:"多引脚.enet",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(banks))});
    await act("#scan");await click("#banks > summary");
    assert.match(await find("#bank-source").textContent(),/网名与多个供电引脚相符/);
    assert.match(await find("#bank-pins summary").textContent(),/43/);
    assert(await find("#bank-pins p").isHidden());
    await click("#bank-pins summary");await visible("#bank-pins p");await fit();
    assert.equal(await bankRows.count(),8);
    await click("#bank-pages button:last-child");assert.equal(await bankRows.count(),2);
    await find("#bank-search").fill("c9");
    assert((await find("#bank-rows th").allTextContents()).includes("C9"));
    await find("#bank-search").fill("img");
    assert((await find("#bank-name").textContent()).includes(unusual));
    assert.equal(await find("#banks img,#bank-pins").count(),0);
    await fit();await act("#clear");
    assert.equal(await find("#bank-search").inputValue(),"");
    assert.equal(await bankRows.count(),0);
    // A contradictory pin must not silently restore the competing VOUT suggestion.
    pinInfoMap[44]={number:"44",name:"GND",net:"+VCC5"};
    parts.reg={props:{Designator:"U9",Type:"IC","Output Voltage":"3.3V"},
      pinInfoMap:{1:{number:"1",name:"VOUT",net:"+VCC5"}}};
    await page.setInputFiles("#netlist",{name:"冲突.enet",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(banks))});
    await act("#scan");await click("#banks > summary");
    assert.match(await find("#bank-source").textContent(),/冲突.*U8\.44.*GND/);
    await click("#bank-focus");
    const rail=find('[data-net="+VCC5"]');
    assert.match(await rail.locator(".proposal").textContent(),/冲突.*U8\.44.*GND/);
    assert.equal(await rail.locator(".proposal button").count(),0);
    assert(await rail.locator(".unit input").isEditable());
    await act("#clear");
    await page.setInputFiles("#netlist",bankFile);
    await page.setInputFiles("#config",{name:"no-voltage.json",mimeType:"application/json",
      buffer:Buffer.from(JSON.stringify({checks:{voltage:false}}))});
    await act("#scan");
    assert(await find("#banks").isHidden());
    assert.equal(await find("#bank-net option").count(),0);
    await act("#clear");
    // Similar catalogue codes and references must not accidentally match by substring.
    const gaps=JSON.parse(readFileSync(path.join(root,"margin_sentinel/workbench.enet")));
    const components=gaps.components;
    for(const [key,part] of [["filter","TEST-1"],["upper","TEST-1"],["lower","TEST-10"]]){
      delete components[key].props["Voltage Rating"];
      components[key].props["Supplier Part"]=part;
    }
    components.lower.props.Designator="C10";
    for(let i=1;i<=4;i++){
      const other=JSON.parse(JSON.stringify(components.lower));
      other.props.Designator="C"+(10+i);other.props["Supplier Part"]="Z-"+i;
      components["extra-"+i]=other;
    }
    await page.setInputFiles("#netlist",{name:"缺限值.enet",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(gaps))});
    await act("#scan");await click("#followup summary");await fit();
    await click('[data-task="reason-missing_voltage_rating"]');
    assert.equal(await find(".finding").count(),7);
    await click('[data-task="rating-0"]');
    assert.deepEqual((await find(".finding .part").allTextContents()).sort(),["C1","C3"]);
    await click("#rating-pages button:last-child");
    assert.equal(await find("#rating-groups .group").count(),2);
    await click("#rating-pages button:first-child");
    assert.equal(await find('[data-task="rating-0"]').getAttribute("aria-pressed"),"true");
    await click("#reset-results");assert.equal(await find(".finding").count(),11);
    await click('[data-task="reason-rail_unmapped"]');assert.equal(await find(".finding").count(),4);
    await find('[data-net="BUS"] .unit input').fill("48");await act("#apply");
    assert.equal(await find(".finding").count(),11);assert(await find("#active-filter").isHidden());
    await click('[data-task="reason-rail_unmapped"]');assert.equal(await find(".finding").count(),1);
    await act("#clear");
    // Unusual net names are data. They must survive editing and rendering.
    const input=JSON.parse(readFileSync(path.join(root,"margin_sentinel/workbench.enet")));
    const marker='</summary><img src=x onerror=alert(1)>';
    input.components.bleed.pinInfoMap["2"].net="__proto__";
    input.components.filter.pinInfoMap["2"].net=marker;
    await page.setInputFiles("#netlist",{name:"特殊网名.enet",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(input))});
    await act("#scan");assert.equal(await find("#rails img").count(),0);
    assert((await find("#rails").textContent()).includes(marker));
    await find('[data-net="__proto__"] .unit input').fill("-52");
    await act("#apply");assert.equal(await find(".tile.violation b").textContent(),"1");
    await fit();await act("#stop");await visible("#ended");
    if(child.exitCode===null)await once(child,"exit");
    assert.equal(child.exitCode,0);assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    console.log("OK: Chrome "+browser.version()+", local import, edits, conflicts, pending checks, rating filters, capacitor banks, download replay, six widths, no external page requests");
  }finally{
    if(browser)await browser.close();
    if(child.exitCode===null)child.kill();
    if(path.dirname(temp)===path.resolve(tmpdir())&&path.basename(temp).startsWith("margin-ui-"))
      rmSync(temp,{recursive:true,force:true});
  }
}
run().catch(e=>{console.error(e);process.exitCode=1});
