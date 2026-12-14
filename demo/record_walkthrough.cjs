// Record actual local interactions with Playwright. No external URLs or model APIs.
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path"),{pathToFileURL}=require("node:url");
const {execFileSync,spawnSync}=require("node:child_process");
const {chromium}=require("playwright-core");
const root=path.resolve(__dirname,"..");
process.chdir(root);
const out="demo/out/film09", check="demo/out/check";
const read=file=>JSON.parse(fs.readFileSync(file,"utf8"));
const py=process.env.PYTHON||"python";
const flags={encoding:"utf8",windowsHide:true,env:{...process.env,PYTHONUTF8:"1"}};
const evidence=read(check+"/evidence.json");
const stats=read("docs/board-benchmark.json");
assert.equal(evidence.version,stats.version);
assert.equal(stats.cases.length,4);
const live=evidence.mode==="live";
fs.mkdirSync(out,{recursive:true});
const ff=process.env.FFMPEG||execFileSync(py,["-c","import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"],flags).trim();
const FULL=!process.argv.includes("--preview");
const names=[],issues=[];
const style=`
  *{box-sizing:border-box}body{margin:0;font-family:'Microsoft YaHei','Noto Sans CJK SC',sans-serif;background:#0c2332;color:#e9f4ff}
  #frame{height:624px;width:1280px;overflow:hidden;position:relative}
  #frame>img{height:624px;width:1280px;display:block}
  footer{display:flex;height:96px;padding:0 44px;align-items:center;gap:26px;background:#091c29;border-top:1px solid #2b495a}
  footer b{color:#5ce1c7;font-size:20px;flex-shrink:0;padding-right:27px;border-right:1px solid #315162;line-height:34px}
  footer span{font-size:25px;font-weight:500;letter-spacing:.2px;white-space:nowrap}
  footer small{font:700 18px Consolas;color:#a3b8c8;margin-left:auto}
  .slide{padding:50px 70px 20px;height:100%;background:radial-gradient(ellipse at 85% 25%,#164354 0,transparent 62%),#0c2332}
  .kicker{color:#65e2ce;letter-spacing:3px;font-size:20px;font-weight:700}
  .kicker em{font:normal 18px Consolas;margin-left:18px;letter-spacing:1px;color:#bfd5de}
  h1{font-size:47px;letter-spacing:-1px;margin:23px 0 22px}h2{margin:0 0 12px;font-weight:600;font-size:30px}
  strong{color:#65e2ce}i{font-style:normal;color:#ff9694}
  .hero{display:grid;grid-template-columns:1.15fr 1fr;gap:38px;align-items:center;margin-top:66px}
  .hero h1{font-size:64px;line-height:1.35;margin:10px 0 28px}
  .hero p,.point{font-size:23px;line-height:1.55;margin:12px 0;color:#cde3ec}
  .card{padding:25px 32px;border-radius:16px;border:1px solid #477288;background:#102c3f}
  .card small{color:#aac9db;font-size:20px}.card span{font-size:25px}.card strong,.card i{font:700 56px Consolas}
  .card>div{display:flex;align-items:center;justify-content:space-between;margin:18px 0}
  .card hr{border:0;border-top:1px solid #365367}
  .meter{height:13px;border-radius:7px;background:#30556a;overflow:hidden;position:relative}
  .meter:after{content:"";height:100%;width:3px;position:absolute;left:90.9%;background:#fff}
  .meter b{height:100%;border-radius:7px}
  table{width:100%;border-collapse:collapse;font-size:22px;text-align:right}
  td,th{padding:14px 20px;border-bottom:1px solid #355364}
  th{background:#16384a;color:#a9c9d3;font-size:19px}
  th:first-child,td:first-child{text-align:left}td{font-family:Consolas,'Microsoft YaHei',sans-serif}
  .prompt{margin-top:30px;background:#081b27;font:28px/1.6 Consolas,monospace;border:1px solid #345567;border-radius:14px;padding:22px 30px;color:#74e5ce}
  .note{font-size:19px;color:#a6c1cb;margin-top:20px}
  .cursor{position:absolute;filter:drop-shadow(1px 2px 3px #0005);z-index:3}
  .focus{position:absolute;border:3px solid #007d74;border-radius:11px;box-shadow:0 0 0 2px #fff9;z-index:2}
`;
const pad=n=>String(n).padStart(2,"0");
const sum=k=>stats.cases.reduce((a,c)=>a+c[k],0);
const slide=(title,body)=>`<div class="slide"><div class="kicker">裕量哨兵<em>MARGIN SENTINEL　/　v${evidence.version}</em></div>${title?`<h1>${title}</h1>`:''}${body}</div>`;
const values=evidence.corner.r1_ratios.map(v=>(v*100).toFixed(1));
const hero=slide("",`<div class="hero"><div>
   <div class="kicker">投板前的器件裕量审查</div>
   <h1>同样是 49 V，<br>为什么<i>会越限？</i></h1>
   <p>一颗 10 kΩ、250 mW 的电阻<br>阻值落到下限，结论就变了。</p>
   </div><div class="card">
   <small>R1　/　功率占用率　·　合成算例</small>
   <div><span>标称 10 kΩ</span><strong style="color:#ffcd73">${values[0]}%</strong></div>
   <div class="meter"><b style="width:${values[0]/1.1}%;background:#ffcd73"></b></div>
   <div><span>下偏 5%</span><i>${values[1]}%</i></div>
   <div class="meter"><b style="width:${values[1]/1.1}%;background:#ff8c8c"></b></div>
   <small>白线为额定功率的 100%</small>
   </div></div>`);
async function record(){
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH,headless:true});
 try{
   const context=await browser.newContext({viewport:{width:1280,height:624},deviceScaleFactor:1.5,offline:true,acceptDownloads:true});
   await context.route("**/*",route=>route.request().url().startsWith('file:')?route.continue():route.abort());
   const page=await context.newPage(), film=await context.newPage();
   for(const p of [page,film])p.on("pageerror",err=>issues.push(String(err)));
   await film.setViewportSize({width:1280,height:720});
   await film.setContent(`<meta charset="utf-8"><style>${style}</style><div id="frame"></div>
      <footer><b></b><span></span><small></small></footer>`);
   const open=async file=>{
     await page.goto(pathToFileURL(path.resolve(file)).href);
     await page.waitForSelector("#evidence .ratio");
     await page.evaluate(()=>document.fonts.ready);
   };
   const pos=async (selector,top=12)=>page.locator(selector).first().evaluate((el,top)=>{
     window.scrollTo(0,el.getBoundingClientRect().top+scrollY-top);
   },top);
   const ratio=async expected=>assert.equal(await page.locator(".ratio").innerText(),expected);
   const shot=async(chapter,caption,seconds,focus=null,custom=null)=>{
     const number=names.length+1, id=pad(number);
     const png=custom?null:(await page.screenshot({animations:"disabled"})).toString("base64");
     const rect=focus?await page.locator(focus).first().boundingBox():null;
     if(rect)assert.ok(rect.y>=-2&&rect.y+rect.height<=626,`focus outside frame ${id}: ${JSON.stringify(rect)}`);
     await film.evaluate(async({chapter,caption,id,png,custom,rect})=>{
       const stage=document.querySelector("#frame");
       stage.replaceChildren();
       if(custom)stage.innerHTML=custom;
       else{
         const img=document.createElement("img");img.src="data:image/png;base64,"+png;
         stage.append(img);await img.decode();
         if(rect){
           const ring=document.createElement("div");
           ring.className="focus";
           ring.style.cssText=`left:${rect.x-5}px;top:${rect.y-5}px;width:${rect.width+10}px;height:${rect.height+10}px`;
           stage.append(ring);
           const cursor=document.createElement("div");cursor.className="cursor";
           cursor.style.cssText=`left:${Math.min(1240,rect.x+rect.width-8)}px;top:${Math.min(585,rect.y+rect.height-9)}px`;
           cursor.innerHTML='<svg width="29" height="36" viewBox="0 0 29 36"><path fill="#102c3b" stroke="white" stroke-width="2" d="M2 2L26 20H16L22 32L16 34L10 22L3 30Z"/></svg>';
           stage.append(cursor);
         }
       }
       document.querySelector("footer b").textContent=chapter;
       document.querySelector("footer span").textContent=caption;
       document.querySelector("footer small").textContent=id;
       await Promise.all(Array.from(stage.querySelectorAll("img"),img=>img.decode()));
       await document.fonts.ready;
       const foot=document.querySelector("footer");
       if(foot.scrollWidth>1280||stage.scrollHeight>624)throw Error("layout overflow "+id);
     },{chapter,caption,id,png,custom,rect});
     const file=id+".png";
     await film.screenshot({path:out+"/"+file,animations:"disabled"});
     names.push({file,seconds,chapter,caption});console.log(id,chapter,caption);
   };
   async function motion(frames, callback, atEnd=false){
     const s=names.at(-1),sequence=[];
     if(!FULL)return;
     for(let i=0;i<frames;i++){
       const p=(i+1)/frames;
       await callback(p,i);
       const file=pad(names.length)+"-"+pad(i)+".png";
       await film.screenshot({path:out+"/"+file,animations:"disabled"});
       sequence.push({file,frames:1});
     }
     const base={file:s.file,frames:25*s.seconds-frames};
     s.sequence=atEnd?[base,...sequence]:[...sequence,base];
   }
   // Move the pointer along the actual report, then activate the same target.
   async function moveTo(selector){
     const a=await film.locator(".cursor").boundingBox(),b=await page.locator(selector).boundingBox();
     await motion(13,async p=>{
       const f=p*p*(3-2*p);
       await film.locator(".cursor").evaluate((n,{x,y})=>{n.style.left=x+'px';n.style.top=y+'px'},
          {x:a.x+(b.x+b.width-8-a.x)*f,y:a.y+(b.y+b.height-9-a.y)*f});
     },true);
   }
   async function traceSlide(bad){
     const captured=(await page.locator(".trace").screenshot({animations:"disabled"})).toString("base64");
     const title=bad?'把推荐工作上限错当成极限值':'用原文核对宿主给出的 6 V';
     return slide(title,`<div style="display:grid;grid-template-columns:1fr 410px;gap:40px;align-items:center">
       <div class="card"><small>IP5306　/　合成网表 U1　·　VIN</small>
       <div><span>第 6 节　极限参数</span><strong>6 V</strong></div>
       <hr><div><span>第 7 节　推荐上限</span><i style="color:#ffcd73">5.5 V</i></div>
       <small>${bad?'反向测试 · 手动构造错误响应':'宿主响应回放 · 未调用在线服务'}</small></div>
       <div><img src="data:image/png;base64,${captured}" style="width:100%;border-radius:12px">
       <div class="note">报告截图　/　U1 耐压裕量</div></div>
       </div>`);
   }
   const card=(chapter,caption,seconds,body)=>shot(chapter,caption,seconds,null,body);
   await card("设计问题","硬件工程师在投板前，如何找出只在边界条件下越限的器件？",5,hero);
   await motion(27,p=>film.evaluate(p=>{
     document.querySelectorAll(".meter b").forEach((n,i)=>{
       n.style.transformOrigin="left";n.style.transform="scaleX("+(1-(1-Math.max(0,Math.min(1,(p-.18*i)/.82)))**3)+")";
     });
   },p));
   await open(check+"/corners.study.html");
   await page.locator('[aria-label^="R1 功率裕量 标称阻值"]').click();
   await pos("#corners");
   await ratio("96.0%");
   await shot("合成网表","把输入从 36 V 升到 49 V。标称 10 kΩ 时，R1 还没达到 250 mW。",6,'[aria-label^="R1 功率裕量 标称阻值"]');
   await moveTo('.atlas [aria-label^="边界 3 "]');
   await page.locator('.atlas [aria-label^="边界 3 "]').click();
   await ratio("101.1%");
   await shot("公差复验","点选 49 V 与 9.5 kΩ 的组合。功耗升至约 253 mW，原方案越限。",6,'.atlas [aria-pressed=true]');
   await pos("header",0);
   await shot("候选方案","原方案的越限会触发拦截。试着切到候选复验，不用改动网表。",4,'[data-mode="candidate"]');
   await page.locator('[data-mode="candidate"]').click();
   await pos("#corners");
   await ratio("50.5%");
   await shot("换料假设","保留同一组条件，只看 500 mW 的候选功率等级，R1 占用降到 50.5%。",6,'.atlas [aria-pressed=true]');
   const triage=JSON.parse(execFileSync(py,["-m","margin_sentinel.cli","triage","--report",check+"/corners.study.html",
     "--condition","边界 3","--out",out],flags));
   const threshold=triage.top_pairs.find(p=>p.nets.join("/")==="BUS/GND");
   assert.equal(threshold.violation_v,evidence.threshold.violation_v);
   assert.equal(threshold.first_violation.severity,"violation");
   await page.goto(pathToFileURL(triage.html).href);
   await page.waitForSelector("#panel .big");
   await page.evaluate(()=>document.fonts.ready);
   await pos("nav",10);
   assert.match(await page.locator("#panel .big").innerText(),/48[.]73397/);
   await shot("反算阈值","回到原方案。由 250 mW 和 9.5 kΩ 反算，约 48.734 V 就会越限。",6,"#panel .big");
   const sch=live?check+"/marginal.study.html":"demo/marginal.study.html";
   await open(sch);
   const project=JSON.parse(await page.locator("#payload").textContent());
   const c1=project.schematic.targets.gge1;
   assert.equal(c1.x,evidence.schematic.x);assert.equal(c1.y,evidence.schematic.y);
   const eda=live?evidence.editor.version:stats.cases[0].eda;
   await card("自建工程","再看嘉立创 EDA 工程。工具在副本中导出网表、BOM 和原理图。",6,slide("从原理图追到每一条审查记录",`
      <p class="point">${project.project}.eprj3　·　嘉立创 EDA 专业版 ${eda}</p>
      <div class="prompt" style="font-size:24px">margin-sentinel scan --project cases/marginal/${project.project}.eprj3<br>　--schematic --study demo/conditions.json --fail-on violation</div>
      <div class="card" style="margin-top:26px;display:flex;align-items:center;gap:50px">
       <div><strong>${Object.keys(project.schematic.targets).length}</strong><span>　器件</span></div>
       <div><strong>${project.original.runs.length}</strong><span>　工况</span></div>
       <div><strong>${project.original.summary.total}</strong><span>　检查项</span></div></div>
      <div class="note">${live?'本次实机导出 · CLI 连接与版本匹配通过':'回放已保存的工程导出'}　/　C1　·　${evidence.schematic.page}　·　X ${c1.x}　Y ${c1.y}</div>`));
   await page.locator('[aria-label^="C1 耐压裕量 降压"]').click();
   await pos("#metrics",12);
   await ratio("72.0%");
   await shot("电容耐压","先看 C1 在 36 V 下的结果，再点选 52 V 的上限工况。",4,'[aria-label^="C1 耐压裕量 降压"]');
   await moveTo('[aria-label^="C1 耐压裕量 上限"]');
   await page.locator('[aria-label^="C1 耐压裕量 上限"]').click();
   await ratio("104.0%");
   await pos("#schematic",314);
   await page.locator(".pin.active").waitFor();
   await shot("原理图联动","点选 C1 的上限工况，图纸同步定位。52 V 超过了 50 V 额定值。",6,'.pin.active');
   await page.locator('[data-mode="candidate"]').click();
   await ratio("65.0%");
   await pos("#schematic",314);
   await shot("候选复验","切换到 80 V 候选，耐压占用变成 65%。图纸仍保留原设计。",5,'.pin.active');
   await page.locator('#schematic button').click();
   await pos('#schematic');
   await page.locator('[data-ref="R1"]').click();
   await pos('#schematic');
   assert.match(await page.locator('#evidence h2').innerText(),/R1/);
   await shot("反查器件","在整页图纸上点 R1 圆圈，检查项跟着切换，仍是 52 V 工况。",5,'.pin.active');
   await open(check+"/rejected.study.html");
   await page.locator('[aria-label^="U1 耐压裕量 基准"]').click();
   await pos(".trace",230);
   assert.match(await page.locator(".trace").innerText(),/已拒绝/);
   await card("故意填错","合成网表中，把推荐值 5.5 V 错标为极限值。工具识别到工作条件章节，拒绝采用。",7,await traceSlide(true));
   await open(check+"/bus.study.html");
   await page.locator('[aria-label^="U1 耐压裕量 基准"]').click();
   await pos('.trace',230);
   assert.match(await page.locator(".trace").innerText(),/标题行 8 · 数值行 10/);
   await card("宿主回放","再用保存的宿主响应。第 6 节给出 VIN 极限 6 V，摘要和原文行号均可核对。",7,await traceSlide(false));
   await open(check+"/review.study.html");
   await pos('#metrics',16);
   assert.equal(await page.locator('.metric.unknown strong').innerText(),'9');
   await shot("缺少输入","缺少三条电压映射，9 项都待确认。优先补录影响检查项最多的网络。",5,'#netrows .netrow:first-child');
   const file=read("demo/rails.json");
   const entrySteps=[];
   for(const [net,v] of Object.entries(file.rails)){
      await page.locator(`input[aria-label="${net} 电压 V"]`).fill(String(v));
      if(FULL)entrySteps.push((await page.screenshot({animations:"disabled"})).toString("base64"));
   }
   await pos('#metrics',16);
   await shot("补录电压","按这份示例的假设填入 52 V、5 V 和 4.7 V，导出补录文件。",5,'#exportRails');
   if(FULL){
     const s=names.at(-1);
     s.sequence=[];
     for(const [i,png] of entrySteps.entries()){
       await film.evaluate(async img=>{
         document.querySelector(".focus").style.opacity=0;
         document.querySelector(".cursor").style.opacity=0;
         const content=document.querySelector("#frame img");
         content.src="data:image/png;base64,"+img;await content.decode();
       },png);
       const file="fill-"+i+".png";
       await film.screenshot({path:out+"/"+file,animations:"disabled"});
       s.sequence.push({file,frames:18});
     }
     s.sequence.push({file:s.file,frames:25*s.seconds-entrySteps.length*18});
   }
   const download=page.waitForEvent("download");
   await page.locator("#exportRails").click();
   const downloaded=await download;
   await downloaded.saveAs(out+"/rails.json");
   assert.deepEqual(read(out+"/rails.json"),file);
   const cmd=["-m","margin_sentinel.cli","recheck","--report",check+"/review.study.html","--inputs",out+"/rails.json","--out",out,"--fail-on","violation"];
   const run=spawnSync(py,cmd,flags);
   assert.equal(run.status,1,run.stderr);
   const replay=JSON.parse(run.stdout);
   assert.deepEqual(replay.summary.by_severity,evidence.recheck.after);
   await open(replay.study.html);
   await pos('#metrics',20);
   await page.locator('#delta button').first().click();
   await pos('#metrics',20);
   await ratio("108.2%");
   await shot("离线复算","用下载的 JSON 重新计算，发现 2 项违规、1 项临界。退出码 1 拦截原方案。",6,'#delta');
   const fmt=n=>n.toLocaleString("en-US");
   const total=key=>stats.cases.reduce((a,c)=>a+c.before[key],0);
   await card("真实工程","四个公开工程共 71 页。每个工程实测两次定位，离线复算三次，逐次比对摘要。",7,
    slide(`${fmt(sum("targets"))} 个器件　·　${fmt(sum("symbols"))} 个原理图符号`,`
    <table><tr><th>公开样例</th><th>图页</th><th>器件</th><th>符号</th><th>检查项</th><th>初始待确认</th><th>复算中位数</th></tr>
    ${stats.cases.map(c=>`<tr><td>${c.case}</td><td>${c.pages}</td><td>${fmt(c.targets)}</td><td>${fmt(c.symbols)}</td><td>${fmt(c.checks)}</td><td style="color:#ffcd73">${fmt(c.before.unknown)}</td><td>${c.median_recheck_seconds.toFixed(3)} s</td></tr>`).join("")}
    </table><div class="point">初始 ${fmt(sum('checks'))} 项检查中，<b style="color:#ffcd73">${fmt(total("unknown"))} 项待确认</b>。缺少网络电压或限值时，保留未知。</div>
    <div class="note">Windows　本机实测　/　JLCEDA Pro ${eda}　/　定位覆盖与电气判定分开统计</div>`));
   const paired=stats.cases.map(c=>c.ratings_comparison);
   const prior=paired.reduce((n,r)=>n+r.overload_before,0);
   const added=paired.reduce((n,r)=>n+r.overload_replaced,0);
   const pending=paired.reduce((n,r)=>n+(r.next_reason.rail_unmapped||0),0);
   const bounds=paired.reduce((n,r)=>n+r.coverage.inverted,0);
   assert.equal(pending,added);
   await card("补齐依据","核对 27 个料号，为 "+added+" 项补到了连续工作限值。仍缺网络电压的项目继续待确认。",7,
    slide("同一份网表，增加 27 个已核对料号",`
     <div class="point">四板对照　/　把短时过载电压和连续直流工作电压分开处理</div>
     <div class="card" style="margin:24px 0">
      <div><span>仅有电阻过载参数的检查</span><strong>${fmt(prior)} → ${fmt(prior-added)}</strong></div>
      <hr><div><span>已补限值，仍缺实际电压</span><i style="color:#ffcd73">${fmt(pending)} 项</i></div>
     </div>
     <div class="point">共 ${fmt(bounds)} 项可反算两端阻容的压差阈值。供电范围、负载和温度仍须核实。</div>
     <div class="note">限值按完整型号、阻值与功率条件匹配　/　逐板数据见 docs/board-benchmark.json</div>`));
   await card("复现方法","下载仓库，运行这一条命令验证六个场景。实物选型还要核对手册、温升和瞬态。",7,
    slide("自己跑一遍，核对每一个数字",`<div class="point">离线复验　·　Python 3.10+　·　使用已保存的工程和宿主证据</div>
      <div class="prompt">python scripts/quickcheck.py</div>
      <div class="point" style="margin-top:36px">接入支持 CLI 的嘉立创 EDA 专业版后，追加 <strong>--live</strong> 重新导出工程。</div>
      <div class="point">边界试算只覆盖声明的直流组合。工具不写回原工程，最终结论需人工复核。</div>
      <div class="card" style="margin-top:35px;font-size:22px">github.com/xiexu-fengshuang/margin-sentinel　　<strong style="font:700 21px 'Microsoft YaHei'">#嘉立创EDA AI生态热身赛</strong></div>`));
   assert.deepEqual(issues,[]);
 }finally{await browser.close()}
}

function compile(){
 let second=0,subtitles="",list="ffconcat version 1.0\n";
 function stamp(t){return pad(Math.floor(t/3600))+":"+pad(Math.floor(t/60)%60)+":"+pad(t%60)+",000"}
 for(const [i,s] of names.entries()){
   subtitles+=`${i+1}\n${stamp(second)} --> ${stamp(second+s.seconds)}\n${s.caption}\n\n`;
   const frames=s.sequence||[{file:s.file,frames:s.seconds*25}];
   assert.equal(frames.reduce((total,f)=>total+f.frames,0),s.seconds*25);
   for(const f of frames)list+=`file '${f.file}'\nduration ${f.frames/25}\n`;
   second+=s.seconds;
 }
 list+=`file '${names.at(-1).file}'\n`;
 fs.writeFileSync(out+"/walkthrough.srt",subtitles.trimEnd()+"\n");
 fs.writeFileSync(out+"/shots.json",JSON.stringify(names,null,2)+"\n");
 fs.writeFileSync(out+"/shots.ffconcat",list);
 console.log(second,"seconds",names.length,"scenes");
 if(!FULL)return;
 const pathVideo=out+"/walkthrough.mp4";
 const filter=`[0:v]fps=25,format=yuv420p[ui];color=c=0x42D1B5:size=1920x6:rate=25[bar];[ui][bar]overlay=x='-w+W*t/${second}':y=H-6:shortest=1`;
 const encode=spawnSync(ff,["-hide_banner","-loglevel","error","-y","-f","concat","-safe","1","-i",out+"/shots.ffconcat",
   "-filter_complex",filter,"-t",String(second),"-an","-c:v","libx264","-pix_fmt","yuv420p","-threads","5",
   "-preset","medium","-crf","16","-movflags","+faststart",pathVideo],{...flags,stdio:"inherit"});
 assert.equal(encode.status,0);
 const inspect=spawnSync(ff,["-hide_banner","-xerror","-i",pathVideo,"-progress","pipe:1","-nostats","-f","null","-"],flags);
 assert.equal(inspect.status,0,inspect.stderr);
 assert.match(inspect.stderr,/Video: h264.*1920x1080.*25 fps/);
 assert.doesNotMatch(inspect.stderr,/Audio:/);
 assert.match(inspect.stdout,new RegExp("frame="+second*25+"[\\r\\n]"));
 console.log("Decoded",second*25,"frames, H.264, 1080p, 25 fps, no audio stream.");
}
record().then(compile).catch(err=>{console.error(err);process.exitCode=1});
