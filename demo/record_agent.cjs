// Silent, source-verified companion film. No third-party images, music or voices.
"use strict";
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const {execFileSync,spawnSync}=require("node:child_process"),{pathToFileURL}=require("node:url");
const {chromium}=require("playwright-core");
process.chdir(path.resolve(__dirname,".."));
const out="demo/out/agent-film", full=!process.argv.includes("--preview"),fps=25;
const py=process.env.PYTHON||"python";
const flags={windowsHide:true,encoding:"utf8",env:{...process.env,PYTHONUTF8:"1"}};
const pad=n=>String(n).padStart(2,"0");
const shots=[],issues=[];
fs.mkdirSync(out,{recursive:true});
console.log(execFileSync(py,["scripts/agent_case.py"],flags).trim());
const ff=process.env.FFMPEG||execFileSync(py,["-c","import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"],flags).trim();
const theme=`
*{box-sizing:border-box}
body{margin:0;color:#f1fafa;background:#0c2534;font:20px/1.55 "Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
header,footer,.row,.columns,.spread{display:flex;align-items:center;justify-content:space-between;gap:18px}
header{height:88px;margin:0 56px;border-bottom:1px solid #31505e}
header b{font-size:23px;letter-spacing:2px}header span{font-size:17px;color:#c0d8df}header .num{font-size:16px;color:#7bded1}
main{height:526px;padding:24px 56px;display:grid;align-items:center}
footer{height:106px;padding:0 56px 5px;background:#081e2b;border-top:1px solid #395160;justify-content:flex-start;white-space:nowrap}
footer b{font-size:21px;color:#62deca;border-right:1px solid #4a6471;padding-right:24px}
footer span{font-size:26px;font-weight:600}footer small{margin-left:auto;font:18px Consolas,monospace;color:#9abac4}
h1,h2,p{margin:0}h1{font-size:61px;line-height:1.4;letter-spacing:-1px}h2{font-size:42px;line-height:1.32}p{color:#c0d7e0;font-size:22px;max-width:24em;line-height:1.65}
.cyan{color:#69e3cc}.red{color:#ff9693}.gold{color:#ffcf7e}.dim{color:#9fc0cc}
.mono,.num,code{font-family:Consolas,"Microsoft YaHei",monospace}
.tag{font-weight:600;color:#77e3ce;font-size:19px;line-height:1.5;letter-spacing:1.3px;margin-bottom:16px}
.intro{display:grid;grid-template-columns:1.12fr 1fr;align-items:center;gap:44px}
.intro p{margin-top:22px}.rack{background:#123447;border:1px solid #355567;border-radius:17px;padding:15px 25px}
.signal{padding:20px 0}.signal+.signal{border-top:1px solid #3b5d6c}
.signal .row{font-size:21px;color:#bdd7e2}.signal b{font-size:28px;color:white}
.signal strong{font:600 32px/1.45 "Microsoft YaHei",sans-serif;color:#68e1ca}
.wire{height:4px;background:#375469;border-radius:2px;display:flex;align-items:center;justify-content:space-between;position:relative;margin:22px 7px 10px}
.wire i{height:4px;background:#68deca;width:100%;position:absolute;transform-origin:left}
.wire u{border-radius:50%;width:13px;height:13px;background:#c0f9ef;z-index:2;box-shadow:0 0 0 5px #123447}
.shot{display:grid;grid-template-columns:355px 1fr;gap:34px;align-items:center}
.shot .value{font-size:66px;font-weight:bold;line-height:1.15;letter-spacing:-1px;margin:20px 0 16px}
.shot .value.narrow{font-size:49px}.shot p{font-size:21px;line-height:1.65}
.capture{background:white;border-radius:14px;overflow:hidden;position:relative}
.capture img{display:block;width:100%}
.caption{color:#b7d1dc;display:flex;gap:14px;align-items:center;font:17px/1.5 "Microsoft YaHei";margin-bottom:10px}
.caption b{font-weight:600;color:#75dece}.label{display:inline-block;font:18px/1.5 "Microsoft YaHei";border:1px solid #547280;padding:5px 12px;border-radius:8px;margin-top:24px;color:#bed8e1}
.mouse{position:absolute;filter:drop-shadow(0 2px 2px #0e29355e);pointer-events:none}
.mouse i{display:block;width:48px;height:48px;border-radius:50%;border:3px solid #038079;position:absolute;top:-23px;left:-23px;opacity:0}
.tracks{display:grid;grid-template-columns:repeat(3,1fr);gap:22px;margin:24px 0 14px}
.tracks .rack{padding:22px}.tracks h2{font:700 36px/1.3 Consolas}.tracks p{font-size:21px;margin:9px 0}
.tracks .volt{font:700 37px/1.5 "Microsoft YaHei";letter-spacing:1px}.tracks .row{border-top:1px solid #395a6b;padding-top:14px;margin-top:19px}
.tracks .row b{color:#67d9c3}
.end{display:grid;grid-template-columns:1fr;gap:22px}
.end code{display:block;font-size:35px;font-weight:bold;padding:18px 26px;background:#133649;border:1px solid #3d6070;color:#88e3ce;border-radius:13px}
.end p{max-width:none}.end .tag{margin:0}
`;

async function create(){
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
 try{
  const ctx=await browser.newContext({offline:true,deviceScaleFactor:1.5,viewport:{width:1280,height:720}});
  await ctx.route(/^https?:/,r=>{issues.push("network request");return r.abort()});
  const ui=await ctx.newPage(),film=await ctx.newPage();
  for(const p of [ui,film])p.on("pageerror",e=>issues.push(e.message));
  await ui.setViewportSize({width:858,height:1230});
  await ui.goto(pathToFileURL(path.resolve("demo/agent.html")).href);
  const payload=JSON.parse(await ui.locator("#payload").textContent()),d=payload.session;
  const events=Object.fromEntries(d.events.map(e=>[e.key,e.result]));
  assert.equal(d.inference.priority.answer.choice,"VLOGIC");
  assert.equal(d.inference.direct.answer.voltage_max_v,5.5);
  assert.equal(d.priority.used,"BUS");
  assert.equal(events.focused.extractions[0].source_lines.voltage_max_v,10);
  assert.equal(events.rest.candidate.by_severity.pass,9);
  await film.setContent(`<meta charset=utf-8><style>${theme}</style>
    <header><div class="row"><svg width="34" height="26"><path d="M0 14H7L13 2L20 23L26 9L29 14H34" stroke="#67dfc9" stroke-width="3" fill="none"/></svg>
    <b>裕量哨兵</b><span>本机 Qwen2.5 1.5B　/　MCP 工具实测</span></div>
    <span class="num">#嘉立创EDA AI生态热身赛</span></header><main></main>
    <footer><b></b><span></span><small></small></footer>`);

  async function scene(chapter,caption,seconds,html){
   const n=shots.length+1,id=pad(n);
   await film.evaluate(async({id,html,caption,chapter})=>{
    const q=s=>document.querySelector(s);
    q("main").innerHTML=html;
    q("footer b").textContent=chapter;q("footer span").textContent=caption;q("footer small").textContent=id;
    await Promise.all([...document.images].map(i=>i.decode()));
    await document.fonts.ready;
    for(const selector of ["header","main","footer","main>div"]){
     const area=q(selector);
     if(area.scrollWidth>area.clientWidth+1 || area.scrollHeight>area.clientHeight+1)throw Error("overflow "+id+" "+selector);
    }
    const bounds=q("main>div").getBoundingClientRect();
    if(bounds.y<94||bounds.bottom>606)throw Error("crop "+id+" "+JSON.stringify(bounds));
   },{id,html,caption,chapter});
   const file=id+".png";
   await film.screenshot({path:path.join(out,file)});
   const item={file,chapter,caption,seconds,frames:fps*seconds,lead:[],tail:[]};
   shots.push(item);console.log(id,caption);
   return item;
  }
  async function motion(count,apply,tail=false){
   if(!full)return;
   const s=shots.at(-1), prefix=pad(shots.length)+(tail?"b":"a");
   for(let i=0;i<count;i++){
    const p=i/count, f=p*p*(3-2*p);
    await apply(f);
    const file=prefix+pad(i)+".png";
    await film.screenshot({path:path.join(out,file)});
    s[tail?"tail":"lead"].push(file);
   }
   await apply(1);
  }
  const cursor=`<div class="mouse"><i></i><svg width="28" height="34" viewBox="0 0 29 36"><path fill="#102c3b" stroke="white" stroke-width="2" d="M2 2L26 20H16L22 32L16 34L10 22L3 30Z"/></svg></div>`;
  const select=async k=>ui.locator("nav [data-key="+k+"]").click();
  async function crop(first,last=first){
   const a=await ui.locator(first).first().boundingBox(),b=await ui.locator(last).last().boundingBox();
   const panel=await ui.locator("#panel").boundingBox();
   const y=Math.ceil(a.y)-(first===".device"?0:8);
   const clip={x:Math.floor(panel.x)-10,y,width:Math.ceil(panel.width)+20,height:Math.ceil(b.y+b.height)-y+8};
   const src=(await ui.screenshot({clip,animations:"disabled"})).toString("base64");
   return {html:`<div class="capture"><img src="data:image/png;base64,${src}"></div>`,clip};
  }
  function evidence(step,heading,value,tone,detail,capture,source,small=""){
   const narrow=value.length>7?" narrow":"";
   return `<div class="shot"><div><div class="tag">${step}</div><h2>${heading}</h2>
    <div class="value ${tone}${narrow}">${value}</div><p>${detail}</p>${small?`<div class="label">${small}</div>`:""}</div>
    <div><div class="caption"><b>实测页回放</b><span>${source}</span></div>${capture.html}</div></div>`;
  }
  async function mark(capture,selector,color){
   const rect=await ui.locator(selector).first().boundingBox();
   const scale=(await film.locator(".capture").boundingBox()).width/capture.clip.width;
   const bounds={x:(rect.x-capture.clip.x)*scale,y:(rect.y-capture.clip.y)*scale,
     w:rect.width*scale,h:rect.height*scale,color};
   await film.locator(".capture").evaluate((host,{x,y,w,h,color})=>{
    const ring=document.createElement("div");
    ring.id="mark";
    Object.assign(ring.style,{position:"absolute",top:(y+1)+"px",left:(x-5)+"px",
       width:(w+10)+"px",height:(h-2)+"px",border:"3px solid "+color,borderRadius:"8px"});
    host.append(ring);
   },bounds);
   await motion(18,p=>film.locator("#mark").evaluate((el,p)=>{
    el.style.clipPath="inset(0 "+(100-100*p)+"% 0 0)";
   },p));
   await film.screenshot({path:path.join(out,shots.at(-1).file)});
  }
  async function point(capture,from,to){
   const {clip}=capture, origin=await film.locator(".capture").boundingBox();
   const at=async s=>{
    const el=await ui.locator(s).first().boundingBox();
    const f=origin.width/clip.width;
    return {x:origin.x+f*(el.x+el.width*.68-clip.x),y:origin.y+f*(el.y+el.height*.6-clip.y)};
   };
   const a=await at(from),b=await at(to);
   await film.locator("main").evaluate((node,html)=>node.insertAdjacentHTML("beforeend",html),cursor);
   await motion(18,p=>film.evaluate(({x,y,p})=>{
    const cur=document.querySelector(".mouse");cur.style.left=x+"px";cur.style.top=y+"px";
    cur.firstChild.style.opacity=String(Math.max(0,1-Math.abs(p-.95)*15));
   },{x:a.x+(b.x-a.x)*p,y:a.y+(b.y-a.y)*p,p}),true);
  }

  const signals=d.priority.choices.slice(0,2).map(n=>`<div class="signal">
   <div class="row"><b class="mono">${n.net}</b><span>只缺此电压　<strong>${n.sole} 项</strong></span></div>
   <div class="wire"><i></i>${"<u></u>".repeat(n.sole)}</div></div>`).join("");
  await scene("投板前复核","两条网络都能补齐四项检查，先核对哪一条？",4,
   `<div class="intro"><div><div class="tag">合成网表　/　工程复验</div><h1>都能补齐 4 项，<br><span class="cyan">先查哪条电源？</span></h1>
   <p>3 次本机推理　·　9 次 MCP 工具调用<br>模型提议，宿主核对，规则计算。</p></div><div class="rack">${signals}</div></div>`);
  await motion(20,f=>film.evaluate(f=>{
   document.querySelectorAll(".wire i").forEach(n=>n.style.transform="scaleX("+f+")");
   document.querySelectorAll(".wire").forEach(n=>n.querySelectorAll("u").forEach((el,i)=>el.style.opacity=String(.3+.7*Math.min(1,Math.max(0,f*4-i)))));
  },f));
  const nets=JSON.parse(fs.readFileSync("examples/study/bus.enet","utf8")).components;
  const tracks=d.priority.choices.map(n=>{
   const refs=Object.values(nets).filter(c=>Object.values(c.pinInfoMap).some(p=>p.net===n.net)).map(c=>c.props.Designator);
   return `<div class="rack"><h2>${n.net}</h2><p>${refs.join("　·　")}</p><div class="row"><b>输入假设</b><span class="volt">${n.assumed_volts} V</span></div></div>`;
  }).join("");
  await scene("案例输入","网表先留空三路电位。后续补录使用样例设定，没有实物测量。",5,
   `<div><div class="tag">examples/study/bus.enet　/　合成电路</div><h2>6 个器件，<span class="gold">9 项待确认</span></h2>
   <div class="tracks">${tracks}</div><p style="max-width:none">输入取自 config.json 和 plan.json 的“上限”工况。</p></div>`);
  await select("direct");
  const direct=await crop("#panel .compare","#panel code");
  await scene("模型报数","Qwen 报出 5.5 V。这是推荐工作上限，工具拒绝当作耐压极限。",5,
   evidence("U1　/　IP5306 输入供电","模型直接回答", "5.5 V","red","手册中有这个数，但它属于推荐工作条件。",direct,"第 2 步　·　拒绝采用","真实模型回答　/　本地回放"));
  await mark(direct,"#panel .compare .tile:first-child","#c74446");
  await select("focused");
  const focused=await crop("#panel .compare","#panel code");
  await scene("回查原文","让模型选择原文行。程序从第 10 行读出 6 V，再核对引脚和章节。",5,
   evidence("U1　/　IP5306 输入供电","换成选择原文行","6 V","cyan","输入供电极限已核实。AUX 的实际电位仍待确认。",focused,"第 3 步　·　模型选择 A，工具按行取值","文本摘要一致"));
  await mark(focused,"#panel .compare .tile:first-child","#009981");
  await scene("决定顺序","两条网络同分，模型选择 VLOGIC。宿主按约定先查假设电压较高的 BUS。",6,
   `<div class="intro"><div><div class="tag">优先级　/　模型建议与宿主核验</div><h2>先看只缺一条电压<br>的检查有多少。</h2>
   <p>若数量相同，本例约定先查假设电压较高的网络。<br>此排序不代表通用风险等级。</p></div>
   <div class="rack"><div class="signal"><div class="row"><span>模型原回答</span><span>4 项</span></div>
   <div class="row"><h2 class="mono gold">${d.inference.priority.answer.choice}</h2><b>5 V</b></div></div>
   <div class="signal"><div class="row"><span>按同分规则核对后</span><span>4 项</span></div>
   <div class="row"><h2 class="mono cyan">${d.priority.used}</h2><b>52 V</b></div></div></div></div>`);
  await select("priority");
  const logic='button[data-net="VLOGIC"]',bus='button[data-net="BUS"]';
  await ui.locator(logic).click();
  assert.equal(await ui.locator("#detail .counts b").first().innerText(),"0");
  const before=await crop(".probes","#detail .counts");
  await scene("单独补录","从同一快照单独补入 VLOGIC 的 5 V，四项通过，五项仍待确认。",5,
   evidence("离线对照　/　VLOGIC","只补 5 V","0 项违规","cyan","这四项可以判断。还有五项缺电压，暂时无法确认。",before,"补充对照　·　只填 VLOGIC","从相同快照分别复算"));
  await mark(before,logic,"#008775");
  await point(before,logic,bus);
  await ui.locator(bus).click();
  assert.equal(await ui.locator("#detail .counts b").first().innerText(),"2");
  const after=await crop(".probes","#detail .counts");
  await scene("单独补录","回到起点，只补 BUS 的 52 V。四项里有两项违规，一项临界。",5,
   evidence("原会话　/　BUS","只补 52 V","2 项违规","red","可判定的数量一样，但这次提前暴露了两个风险。",after,"原会话第 6 步　·　只填 BUS","两次实验未叠加电压"));
  await mark(after,bus,"#c74446");
  await select("original");
  const original=await crop(".device");
  const values=k=>Object.fromEntries(events[k].focus.connected_checks.examples.map(r=>[r.id,r.ratio_text]));
  const orig=values("original"), alt=values("candidate");
  await scene("定位器件","补齐其他电位后，查 BUS 的四项。C1 耐压和 R1 功率均超过额定值。",5,
   evidence("上限工况　/　原方案","R1 功率占用",orig["power:bleed"],"red",
    "52² / 10,000 = 270.4 mW。<br>右图取整显示为 270 mW。<br>C1 耐压占用 "+orig["voltage:filter"]+"。",original,"第 8 步　·　BUS 相关检查","竖线为额定值的 100%"));
  await mark(original,"#panel .device:nth-of-type(2)","#c74446");
  await select("candidate");
  const candidate=await crop(".device");
  await scene("候选复验","假设换用 500 mW 电阻和 80 V 器件，再看相同工况。",5,
   evidence("上限工况　/　候选假设","R1 功率占用",alt["power:bleed"],"cyan",
    "C1、D1 耐压改为 80 V。<br>R1 改为 500 mW。<br>C1 耐压占用 "+alt["voltage:filter"]+"。",candidate,"第 9 步　·　BUS 相关检查","没有改动原工程"));
  await mark(candidate,"#panel .device:nth-of-type(2)","#008775");
  await select("rest");
  const summary=await crop("#panel h3","#panel .counts");
  await scene("全板结论","九项候选检查均通过，原方案的两条违规仍然保留。",4,
   evidence("工况汇总　/　独立判定","原方案仍有","2 项违规","red","候选可用于比较，不能替代原方案的结论或工程师签核。",summary,"第 7 步　·　各检查取最坏工况","合成工况　/　未做实物验证"));
  await mark(summary,"#panel .counts:first-of-type","#c74446");
  await scene("离线复验","运行这条命令，回放模型回答，在本机重新执行工具调用。",5,
   `<div class="end"><div class="tag">裕量哨兵　/　MARGIN SENTINEL</div>
   <h1>三次回答，<span class="cyan">逐步核对。</span></h1><code>python scripts/agent_case.py</code>
   <p>解压后打开 <b class="cyan">demo/agent.html</b> 查看全部九步和两次补充对照。<br>
   Python 3.10+　·　复验无需下载模型或配置 API 密钥</p>
   <span class="mono dim">github.com/xiexu-fengshuang/margin-sentinel</span></div>`);
  assert.deepEqual(issues,[]);
 }finally{await browser.close()}
}

function compile(){
 let time=0,srt="",list="ffconcat version 1.0\n";
 const stamp=n=>`00:${pad(Math.floor(n/60))}:${pad(n%60)},000`;
 const add=(f,n)=>{list+=`file '${f}'\nduration ${n/fps}\n`};
 shots.forEach((s,i)=>{
  srt+=`${i+1}\n${stamp(time)} --> ${stamp(time+s.seconds)}\n${s.caption}\n\n`;
  s.lead.forEach(f=>add(f,1));add(s.file,s.frames-s.lead.length-s.tail.length);s.tail.forEach(f=>add(f,1));
  time+=s.seconds;
 });
 list+=`file '${shots.at(-1).file}'\n`;
 fs.writeFileSync(out+"/film.ffconcat",list);
 fs.writeFileSync(out+"/agent.srt",srt.trimEnd()+"\n");
 console.log("Duration",time,"seconds,",shots.length,"scenes");
 if(!full)return;
 const file=out+"/agent.mp4";
 const filter=`[0:v]fps=25,format=yuv420p[main];color=c=0x66e0cf:size=1920x6:rate=25[bar];[main][bar]overlay=x='-w+W*t/${time}':y=H-6:shortest=1`;
 const cmd=spawnSync(ff,["-hide_banner","-loglevel","error","-y","-f","concat","-safe","1","-i",out+"/film.ffconcat",
   "-filter_complex",filter,"-t",String(time),"-an","-c:v","libx264","-threads","5","-pix_fmt","yuv420p",
   "-preset","medium","-crf","16","-movflags","+faststart",file],{...flags,stdio:"inherit"});
 assert.equal(cmd.status,0);
 const check=spawnSync(ff,["-hide_banner","-xerror","-i",file,"-progress","pipe:1","-nostats","-f","null","-"],flags);
 assert.equal(check.status,0,check.stderr);assert.match(check.stderr,/Video: h264.*1920x1080.*25 fps/);
 assert.doesNotMatch(check.stderr,/Audio:/);
 assert.match(check.stdout,new RegExp("frame="+time*fps+"[\\r\\n]"));
 console.log(time*fps,"frames checked, no audio, 25 fps, 1080p.");
}
create().then(compile).catch(e=>{console.error(e);process.exitCode=1});
