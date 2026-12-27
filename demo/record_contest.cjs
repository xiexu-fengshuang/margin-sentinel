// Silent competition cut. All footage is from the two archived runs or current local pages.
"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const {createHash}=require("node:crypto"),{pathToFileURL}=require("node:url");
const {execFileSync,spawnSync}=require("node:child_process");
const {chromium}=require("playwright-core");
process.chdir(path.resolve(__dirname,".."));
const destination="demo/out/contest-film",py=process.env.PYTHON||"python",fps=25;
const run={windowsHide:true,encoding:"utf8",env:{...process.env,PYTHONUTF8:"1"}};
const ff=process.env.FFMPEG||execFileSync(py,["-c","import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"],run).trim();
const output=name=>path.join(destination,name);
const read=name=>JSON.parse(fs.readFileSync(name,"utf8"));
const pad=n=>String(n).padStart(2,"0");
const clock=t=>"00:"+pad(Math.floor(t/60))+":"+pad(t%60)+",000";
const fmt=n=>n.toLocaleString("en-US");
const films={
 main:["demo/margin-sentinel-v0.9.mp4","124427028afad1de0560a44b61da380ecded3e3ee59f61f88c4713ebf49727ee"],
 agent:["demo/margin-sentinel-agent.mp4","3a4d89e2d111b58ce8144e7388d78bed1b0ab0abe5c91f00716f1276147e0646"],
};
for(const [file,sha] of Object.values(films)){
 assert.equal(createHash("sha256").update(fs.readFileSync(file)).digest("hex"),sha,"changed footage "+file);
}
// [start, section, Chinese subtitle]. Preserve exact cuts in the archived recordings.
const cues=[
 [0,"投板前","投板前复核原理图，能找出只在公差边界越限的电阻吗？"],
 [5,"标称阻值","把输入升到 49 V，10 kΩ 的 R1 消耗 240.1 mW，还没到上限。"],
 [11,"公差下限","点选阻值下偏 5% 的组合。功耗升至约 253 mW，超过 250 mW。"],
 [17,"电位试算","保留 9.5 kΩ，试把 BUS 降到 48 V。功率回到临界区。"],
 [21,"反算分界","点“违规线”，压差约 48.734 V，R1 恰好达到功率上限。"],
 [26,"实机导出","再看自建的嘉立创 EDA 工程，工具从工程副本导出网表和原理图。"],
 [32,"原理图","先看 C1 在 36 V 下的结果，再切到 52 V 上限工况。"],
 [36,"定位器件","选中 C1 的上限工况，图纸同步定位。52 V 超过了 50 V 额定值。"],
 [42,"候选复验","改用 80 V 候选，耐压占用变成 65%。原图保持不变。"],
 [47,"反向查询","点击原理图中的 R1，报告跟着切换，仍是同一工况。"],
 [52,"本机模型","回到合成网表，三路电位留空。后续电压来自样例假设，未经实测。"],
 [57,"拒绝误答","本机 Qwen 回答 5.5 V。它是推荐工作上限，不能当作绝对极限。"],
 [62,"核对手册","改请模型选行。工具从第 10 行读出 6 V，并核对引脚与章节。"],
 [67,"决定顺序","两条网络同分。模型选了 VLOGIC，宿主按预设同分规则改选 BUS。"],
 [73,"对照一","从同一份快照只补 VLOGIC 的 5 V，四项通过，另有五项待确认。"],
 [78,"对照二","回到起点，只补 BUS 的 52 V。这一次发现两项违规。"],
 [83,"工具复算","补齐其他电位，C1 的耐压和 R1 的功率都超过了额定值。"],
 [88,"假设换料","保留工况，比较 500 mW 电阻与 80 V 器件的候选方案。"],
 [93,"保留原判","候选九项通过。原方案的两项违规仍被拦截。"],
 [97,"换个模型","相同任务换四个本机模型。第一轮 LFM 弃答，三套完成流程。"],
 [102,"弃答复核","第二轮只在弃答后交换选项复核。核对原文后，四套都完成了。"],
 [107,"四板验证","四个公开工程共 71 页。实机抽查八处定位，缺资料的检查仍待确认。"],
 [113,"离线复验","解压项目后运行这条命令。可复算示例、回放模型回答并重跑工具。"],
];
const duration=120;
const cuts=[
 ["main",0,17],["trial",0,9],["main",33,26],["agent",4,45],["closing",0,23],
];
assert.equal(cuts.reduce((s,[,,n])=>s+n,0),duration);
fs.mkdirSync(destination,{recursive:true});
console.log(execFileSync(py,["scripts/quickcheck.py","--out",output("check")],run).trim());
const verified=read(output("check/evidence.json")),boards=read("docs/board-benchmark.json");
assert.equal(verified.version,boards.version);
const matrix=verified.matrix;
assert.deepEqual([matrix.baseline.complete,matrix.retry.complete],[3,4]);
const sum=fn=>boards.cases.reduce((n,b)=>n+fn(b),0);
assert.deepEqual([sum(b=>b.pages),sum(b=>b.live_selections),sum(b=>b.browser_trials.comparisons)],[71,8,23710]);

const theme=`
*{box-sizing:border-box}
body{margin:0;background:#0d2636;color:#f3f9fb;font:21px/1.56 "Microsoft YaHei","Noto Sans CJK SC",sans-serif;font-variant-numeric:tabular-nums}
main{height:612px;padding:0 58px;background:radial-gradient(circle at 96% 13%,#164455 0%,transparent 57%),#0c2433}
header,footer,.spread{display:flex;align-items:center;justify-content:space-between}
header{height:80px;border-bottom:1px solid #34515d}
header b{font-size:24px;letter-spacing:1px}header span{font:18px/1.4 Consolas,"Microsoft YaHei",sans-serif;color:#b2d5db;letter-spacing:1px}
header i{font-size:17px;font-style:normal;color:#7ee1d2}
article{height:532px;display:grid;align-items:center}
footer{background:#071e2b;border-top:1px solid #345663;white-space:nowrap;height:108px;padding:0 46px 5px;gap:24px;justify-content:flex-start}
footer b{color:#6be2cc;font-size:21px;border-right:1px solid #42616b;padding-right:24px}
footer span{font-size:25px;font-weight:600;letter-spacing:.12px}footer small{margin-left:auto;font:19px Consolas,monospace;color:#a6c9d8}
h1,h2,h3,p{margin:0}h1{font-size:57px;line-height:1.28;letter-spacing:-1.3px}
h2{font-size:39px;line-height:1.44}h3{font-size:25px;line-height:1.5}
p,.dim{color:#c1dbe4}.green{color:#6ae6cd}.gold{color:#ffd17a}.red{color:#ff9399}
.hint{letter-spacing:1px;color:#74dfc9;font-size:18px;font-weight:600}
.frame{display:grid;grid-template-columns:minmax(0,1fr) 740px;gap:32px;align-items:center}
.frame h2{margin-top:13px}.frame h1{margin:16px 0}.frame p{font-size:21px;line-height:1.64}
.small{font-size:17px;color:#b9cfd7}.view{display:block;border-radius:13px;position:relative;overflow:hidden;box-shadow:0 15px 34px #06182268}
.view img{display:block;width:100%;max-height:475px;object-fit:contain;border-radius:12px;object-position:left center}
.tick{position:absolute;border:3px solid #158b7d;border-radius:9px;background:transparent;pointer-events:none}
.tick.bad{border-color:#d34848}
table{width:100%;border-collapse:collapse;background:#112f40;overflow:hidden;border-radius:14px;margin:19px 0 18px}
td,th{text-align:right;padding:10px 22px;font-size:23px}th{color:#b9d7e1;font-size:19px;font-weight:500;background:#193b4b}
td:first-child,th:first-child{text-align:left}td:first-child{font-weight:bold}td{border-top:1px solid #345363}
tr:last-child{font-weight:700;color:#6de5d0}
code{font:600 36px/1.3 Consolas,monospace;display:block;background:#15394a;border:1px solid #376372;padding:18px 26px;border-radius:13px;color:#7be9d3;margin:24px 0}
.meter{position:relative}.meter::after{position:absolute;left:90.91%;width:3px;top:-7px;bottom:-7px;background:white;content:""}
.end h1{font-size:53px;line-height:1.4}.end .spread{margin-top:30px;color:#b6d1db;font:22px/1.4 Consolas,"Microsoft YaHei"}
`;

const trial=[],closing=[],bottom=[];
function frame(list,name,frames){
 assert.ok(Number.isInteger(frames)&&frames>0);
 list.push([name+".png",frames]);
}
function sequence(name,list,count){
 assert.equal(list.reduce((sum,row)=>sum+row[1],0),count*fps);
 const seq=["ffconcat version 1.0",...list.map(([file,n])=>"file '"+file+"'\nduration "+(n/fps)),"file '"+list.at(-1)[0]+"'"];
 fs.writeFileSync(output(name+".ffconcat"),seq.join("\n")+"\n");
}
async function record(){
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
 try{
  const issues=[];
  const film=await browser.newPage({viewport:{width:1280,height:720},deviceScaleFactor:1.5,offline:true});
  const user=await browser.newPage({viewport:{width:1360,height:1900},deviceScaleFactor:2,offline:true});
  for(const tab of [film,user]){
   tab.on("pageerror",e=>issues.push(e.message));
   await tab.route(/^https?:/,route=>{issues.push("network");return route.abort()});
  }
  await film.setContent(`<!doctype html><html lang="zh-CN"><meta charset="utf-8">
   <style>${theme}</style><body><main>
   <header><b>裕量哨兵　<span></span></b><i>#嘉立创EDA AI生态热身赛</i></header>
   <article></article></main><footer><b></b><span></span><small></small></footer></body></html>`);
  async function body(section,html){
   await film.evaluate(async([section,html])=>{
    document.querySelector("header span").textContent=section;
    document.querySelector("article").innerHTML=html;
    await Promise.all([...document.images].map(img=>img.decode()));
    await document.fonts.ready;
    for(const el of document.querySelectorAll("header,article,article>div,main,footer")){
     if(el.scrollWidth>el.clientWidth+1||el.scrollHeight>el.clientHeight+1)throw Error("clipped "+el.tagName+" "+section);
    }
   },[section,html]);
  }
  const capture=name=>film.screenshot({path:output(name+".png"),clip:{x:0,y:0,width:1280,height:612}});
  // One caption strip for every cut, with no dependency on a player's subtitle support.
  let subtitles="";
  for(const [i,[start,label,caption]] of cues.entries()){
   const id=pad(i+1),end=cues[i+1]?.[0]??duration;
   await film.evaluate(async([id,label,caption])=>{
    const footer=document.querySelector("footer");
    footer.querySelector("b").textContent=label;
    footer.querySelector("span").textContent=caption;
    footer.querySelector("small").textContent=id;
    await document.fonts.ready;
    if(footer.scrollWidth>1280)throw Error("caption too long "+id);
   },[id,label,caption]);
   await film.locator("footer").screenshot({path:output("text"+id+".png")});
   frame(bottom,"text"+id,(end-start)*fps);
   subtitles+=`${i+1}\n${clock(start)} --> ${clock(end)}\n${caption}\n\n`;
  }
  fs.writeFileSync(output("contest.srt"),subtitles.trimEnd()+"\n");
  async function open(name){
   await user.goto(pathToFileURL(path.resolve("demo/"+name+".html")).href);
   await user.evaluate(()=>document.fonts.ready);
  }
  // Capture only the actual panel, not a redrawn copy of a result.
  async function panel(section,title,value,tone,note,tag,host,focus,last=null){
   const el=user.locator(host),bounds=await el.boundingBox();
   const end=last?await user.locator(last).boundingBox():bounds;
   const clip={x:Math.floor(bounds.x),y:Math.floor(bounds.y),width:Math.ceil(bounds.width),
     height:Math.ceil(end.y+end.height-bounds.y)+(last?10:0)};
   const img=await user.screenshot({clip,animations:"disabled"});
   const rect=await user.locator(focus).first().boundingBox();
   const width=Math.min(740,Math.floor(472*clip.width/clip.height));
   await body(section,`<div class="frame"><div><div class="hint">${tag}</div>
    <h2>${title}</h2><h1 class="${tone}">${value}</h1><p>${note}</p></div>
    <div class="view" style="width:${width}px;justify-self:end">
     <img src="data:image/png;base64,${img.toString("base64")}"><div class="tick ${tone==="red"?"bad":""}"></div>
    </div></div>`);
   const k=width/clip.width;
   await film.locator(".tick").evaluate((el,style)=>Object.assign(el.style,style),{
     left:Math.max(0,(rect.x-clip.x)*k-3)+"px",top:Math.max(0,(rect.y-clip.y)*k-2)+"px",
     width:(rect.width*k+6)+"px",height:(rect.height*k+4)+"px"});
  }
  async function stroke(list,key,n){
   const tick=film.locator(".tick");
   for(let j=0;j<14;j++){
    const name=key+"-"+pad(j);
    await tick.evaluate((el,v)=>el.style.clipPath="inset(0 "+v+"% 0 0)",100*(1-j/13)**2);
    await capture(name);frame(list,name,1);
   }
   await capture(key);frame(list,key,n-14);
  }
  await open("thresholds");
  assert.equal(await user.locator("#trial-0").inputValue(),"49");
  const first="#trial-list .trial-row:first-child";
  const check=async(level,usage)=>{
    assert.equal(await user.locator(first).getAttribute("data-level"),level);
    assert.equal(await user.locator(first+" .usage").textContent(),usage);
  };
  const part="R1　/　9.5 kΩ　·　250 mW";
  await check("violation","101.1%");
  await panel("公差下限　/　两端电位试算","原工况 49 V","101.1%","red","不改原始报告，试着只改变一端的电位。",part,"#trial","#trial-0");
  await capture("delta49");frame(trial,"delta49",20);
  await user.fill("#trial-0","48");await check("critical","97.0%");
  await panel("公差下限　/　两端电位试算","试算 48 V","97.0%","gold","功率约 242.5 mW。越限解除，仍需关注临界状态。",part,"#trial",first);
  await stroke(trial,"delta48",80);
  await user.click("#trial-direct");
  await panel("公差下限　/　反算分界","只看两端压差","|ΔV|","green","切换输入方式，再用原始精度核对分界。",part,"#trial",".presets button:nth-child(2)");
  await capture("diff");frame(trial,"diff",22);
  await user.click(".presets button:nth-child(2)");await check("violation","100.0%");
  const threshold=Number(await user.locator("#trial-magnitude").inputValue());
  assert.equal(threshold,Math.sqrt(9500*.25));
  await panel("公差下限　/　反算分界","功率达到上限",threshold.toFixed(3)+" V","red","由 √(额定功率 × 阻值) 反算。显示值取近似，运算保留原始精度。",part,"#trial",first);
  await stroke(trial,"edge",103);

  await open("agents");
  await user.click('[data-key=lfm]');
  await user.click('[data-round=baseline]');
  assert.match(await user.textContent("#result"),/本轮未完成/);
  const baseline="LFM · Granite · Qwen · SmolLM2";
  await panel("相同任务　/　更换本机模型","第一轮完成","3 / 4","gold","LFM 没有选行。缺少可靠限值，流程停在这里。",baseline,".panel","#result","#result");
  await stroke(closing,"stopped",125);
  await user.click('[data-round=retry]');
  assert.match(await user.textContent("#facts"),/6 V · 第 10 行/);
  assert.match(await user.textContent("#result"),/2 项违规/);
  await panel("相同任务　/　弃答后换序复核","第二轮完成","4 / 4","green","交换 A、B 的含义。两次都指向供电输入，再回原文核对 6 V。",baseline,".panel","#facts .fact:nth-child(3)","#result");
  await stroke(closing,"retried",125);
  const row=(name,values)=>`<tr><td>${name}</td>${values.map(v=>"<td>"+fmt(v)+"</td>").join("")}</tr>`;
  const metrics=[b=>b.pages,b=>b.components,b=>b.checks,b=>b.before.unknown,b=>b.live_selections];
  await body("嘉立创 EDA 专业版　/　四个公开工程副本",`<div>
    <div class="spread"><h2>71 页原理图，逐板实机复验</h2><span class="hint">JLCEDA Pro　4.1.128</span></div>
    <table><thead><tr><th>公开工程</th><th>图页</th><th>器件</th><th>检查项</th><th>初始待确认</th><th>实机定位抽查</th></tr></thead>
    <tbody>${boards.cases.map(c=>row(c.case,metrics.map(f=>f(c)))).join("")}${row("合计",metrics.map(sum))}</tbody></table>
    <p>另用假设电压逐对核对网页试算。${fmt(sum(b=>b.browser_trials.comparisons))} 次等级比较与 Python 规则一致。</p>
    <div class="small">原始汇总　docs/board-benchmark.json　　试算不代替实物测量，未改变初始判断。</div>
   </div>`);
  await capture("boards");frame(closing,"boards",150);
  await body("使用项目压缩包　/　Python 3.10+",`<div class="end">
    <div class="hint">本地复验　·　无需在线密钥</div>
    <h1>解压打开 <span class="green">index.html</span><br>在项目根目录复验每一步</h1>
    <code>python scripts/quickcheck.py</code>
    <p>回放已保存的工程导出与模型回答，重新执行规则和 MCP 工具。</p>
    <div class="spread"><span>github.com/xiexu-fengshuang/margin-sentinel</span><span class="green">投板前仍需工程师签核</span></div>
   </div>`);
  await capture("finish");frame(closing,"finish",175);
  await body("嘉立创 EDA 专业版　/　投板前审查",`<div class="frame" style="grid-template-columns:1.27fr 1fr;gap:60px">
    <div><div class="hint">原理图审查　/　AI AGENT + MCP</div>
    <h1 style="font-size:69px;margin:23px 0">同样是 49 V，<br>为什么会<span class="red">越限？</span></h1>
    <p style="font-size:24px">回到原理图定位越限器件，核对模型误读的手册。</p></div>
    <div style="padding:24px 28px;border-radius:18px;background:#143849;border:1px solid #456473">
    <div class="dim">R1　/　250 mW　·　白线为 100%</div>
    <div class="spread" style="margin-top:20px"><h3>标称 10 kΩ</h3><h2 class="gold">96.0%</h2></div>
    <div class="meter" style="height:9px;border-radius:8px;background:#325567;margin:10px 0 26px"><div style="height:100%;border-radius:8px;background:#ffd17a;width:87.27%"></div></div>
    <div class="spread"><h3>阻值下偏 5%</h3><h2 class="red">101.1%</h2></div>
    <div class="meter" style="height:9px;border-radius:8px;background:#325567;margin-top:10px"><div style="height:100%;border-radius:8px;background:#ff9399;width:91.90%"></div></div>
    </div></div>`);
  await film.evaluate(()=>{
    document.querySelector("footer").innerHTML='<b>裕量哨兵</b><span>实机导出　/　模型误答拦截　/　四板复验</span><small>02:00</small>';
  });
  await film.screenshot({path:output("contest-cover.png")});
  assert.deepEqual(issues,[]);
 }finally{await browser.close()}
}
function produce(){
 sequence("trial",trial,9);sequence("closing",closing,23);sequence("bottom",bottom,duration);
 if(process.argv.includes("--preview"))return;
 const args=["-hide_banner","-loglevel","error","-xerror","-y"],filters=[];
 function still(name){
  args.push("-f","concat","-safe","1","-i",output(name+".ffconcat"));
 }
 for(const [i,[type,start,length]] of cuts.entries()){
  if(films[type])args.push("-ss",String(start),"-t",String(length),"-i",films[type][0]);
  else still(type);
  filters.push(`[${i}:v]fps=${fps},trim=end_frame=${length*fps},crop=1920:918:0:0,format=yuv420p,setsar=1,setpts=PTS-STARTPTS[s${i}]`);
 }
 still("bottom");
 filters.push(cuts.map((_,i)=>"[s"+i+"]").join("")+"concat=n="+cuts.length+":v=1:a=0[scenes]",
   `[${cuts.length}:v]fps=${fps},format=yuv420p,setsar=1,setpts=PTS-STARTPTS[text]`,
   "[scenes][text]vstack=inputs=2:shortest=1[video]",
   `color=c=0x68e3cf:size=1920x6:rate=${fps}[bar]`,
   `[video][bar]overlay=x='-w+W*t/${duration}':y=H-6:shortest=1[out]`);
 const target=output("contest.mp4");
 args.push("-filter_complex_threads","3","-filter_complex",filters.join(";"),"-map","[out]","-an",
   "-frames:v",String(duration*fps),"-c:v","libx264","-threads","5","-preset","medium",
   "-crf","14","-pix_fmt","yuv420p","-movflags","+faststart",target);
 const movie=spawnSync(ff,args,{...run,stdio:"inherit"});
 assert.equal(movie.status,0);
 const check=spawnSync(ff,["-hide_banner","-xerror","-i",target,"-progress","pipe:1","-nostats","-f","null","-"],run);
 assert.equal(check.status,0,check.stderr);assert.match(check.stderr,/Video: h264.*1920x1080.*25 fps/);
 assert.doesNotMatch(check.stderr,/Audio:/);assert.match(check.stdout,/frame=3000[\r\n]/);
 console.log("Verified",duration,"seconds,",cues.length,"captions, 3,000 silent frames in",target);
}
// Verify the picture cut and subtitle strip independently. Exclude the animated progress line.
function compareRender(){
 const movie=output("contest.mp4");
 function proof(type,start,length,offset){
  const source=films[type]?["-ss",String(offset),"-i",films[type][0]]:["-f","concat","-safe","1","-i",output(type+".ffconcat")];
  const picture=type==="bottom"?"crop=1920:152:0:920":"crop=1920:918:0:0";
  const ref=type==="bottom"?"crop=1920:152:0:2":"crop=1920:918:0:0";
  const filter="[0:v]"+picture+",setpts=PTS-STARTPTS[a];[1:v]fps=25,"+ref+
      ",format=yuv420p,setpts=PTS-STARTPTS[b];[a][b]ssim=stats_file=-:shortest=1";
  const stats=execFileSync(ff,["-loglevel","error","-xerror","-ss",String(start),"-t",String(length),"-i",movie,
     ...source,"-filter_complex",filter,"-f","null","-"],run);
  const scores=Array.from(stats.matchAll(/All:([0-9.]+)/g),m=>Number(m[1]));
  assert.equal(scores.length,length*fps);
  const min=Math.min(...scores);
  assert(min>.98,"check alignment of "+type);
  return {source:type,at_s:start,length_s:length,offset_s:offset,frames:scores.length,
    min_ssim:min,mean_ssim:Number((scores.reduce((a,x)=>a+x,0)/scores.length).toFixed(6))};
 }
 let at=0;
 const picture=cuts.map(([type,offset,length])=>{
  const stat=proof(type,at,length,offset);at+=length;return stat;
 });
 const captions=proof("bottom",0,duration,0);
 const sha=file=>createHash("sha256").update(fs.readFileSync(file)).digest("hex");
 const data={version:verified.version,duration_s:duration,fps,frames:duration*fps,caption_count:cues.length,
  sources:{main:films.main[0],agent:films.agent[0],trial:"demo/thresholds.html",closing:["demo/agents.html","docs/board-benchmark.json"]},
  sha256:{main:films.main[1],agent:films.agent[1],contest:sha(movie),cover:sha(output("contest-cover.png")),
    srt_lf:sha(output("contest.srt"))},
  picture,captions};
 fs.writeFileSync(output("contest-evidence.json"),JSON.stringify(data,null,2)+"\n");
 console.log("Aligned",at*fps,"frames and",captions.frames,"subtitle strips.");
}
if(process.argv.includes("--verify-render"))compareRender();
else record().then(()=>{
 produce();
 if(!process.argv.includes("--preview"))compareRender();
}).catch(err=>{console.error(err);process.exitCode=1});
