// Competition master. See README.md for the capture, macro and QA workflow.
"use strict";
const fs=require("node:fs"), path=require("node:path"), assert=require("node:assert/strict");
const {execFileSync,spawnSync}=require("node:child_process");
const {createHash}=require("node:crypto");
const {chromium}=require("playwright-core");
const capture=require("./film/capture.cjs"), install=require("./film/plates.cjs");
process.chdir(path.resolve(__dirname,".."));
const root="demo/out/contest-film";
const out=f=>path.join(root,f);
const read=f=>JSON.parse(fs.readFileSync(f,"utf8"));
const sha=f=>createHash("sha256").update(fs.readFileSync(f)).digest("hex");
const py=process.env.PYTHON||"python";
const run={windowsHide:true,encoding:"utf8",env:{...process.env,PYTHONUTF8:"1"},maxBuffer:8*1024*1024};
const ff=process.env.FFMPEG||execFileSync(py,["-c","import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"],run).trim();
const duration=120, fps=25, total=duration*fps;
const pad=(n,len=2)=>String(n).padStart(len,"0");
const time=s=>"00:"+pad(Math.floor(s/60))+":"+pad(s%60)+",000";
const opt=key=>process.argv.includes("--"+key);
const value=(key,def)=>process.argv.find(a=>a.startsWith("--"+key+"="))?.split("=")[1]??def;
const cues=[
  [0,"投板前，49 V 下这颗 10 kΩ、250 mW 电阻够用吗？"],
  [5,"按标称阻值算，功耗是 240.1 mW，低于额定值。"],
  [11,"阻值下偏 5%，功耗就升到约 253 mW，越过额定线。"],
  [17,"保留 9.5 kΩ，降到 48 V，功率回到临界区。"],
  [21,"那电压能升到多少？点「违规线」，约 48.734 V 就触线。"],
  [26,"再看一颗电容。沿着嘉立创 EDA 导出的原理图找到 C1。"],
  [32,"选中 C1，把工况从 36 V 切到 52 V。"],
  [36,"报告自动定位到图上的 C1。它的额定耐压只有 50 V。"],
  [42,"假设换成 80 V 的电容，耐压占用降到 65%，原图不变。"],
  [47,"展开整页，点 R1。同样在 52 V 下，它的耐压占用是 69.3%。"],
  [52,"如果电压没填呢？这份合成网表缺三路电压，九项待确认。"],
  [57,"Qwen 误把推荐上限当成绝对极限。工具拒绝采用 5.5 V。"],
  [62,"改请模型选行。工具核对章节和引脚，从第 10 行读出极限 6 V。"],
  [67,"引脚与网名互证，可试算的接地电容从 110 颗增至 183 颗。"],
  [73,"看 H610 主板。假设供电 5 V，距 80% 临界线只剩 40 mV。"],
  [78,"试把电压上调 5%。这组十颗电容里，五颗转入临界。"],
  [83,"再给四条分压支路各加 100 kΩ 下拉，外接引脚按高阻处理。"],
  [88,"Codex 调用 ngspice。两条支路低于空载标称值的 95%。"],
  [93,"看 RA6E2。原阻值下，最差角只有 3.009 V。"],
  [97,"模型把两臂阻值都缩到 39%，最差角回升到 3.186 V。"],
  [102,"相邻的 47% 档不够。选 39% 时，标称输入功率变为 2.33 倍。"],
  [107,"八次仿真后，程序独立穷举 48 个方案，四个选档全部一致。"],
  [113,"仅核对设定的直流工况。示例电压未实测，投板前仍需人工复核。"],
];
const boards=read("docs/board-benchmark.json");
const sum=fn=>boards.cases.reduce((s,b)=>s+fn(b),0);
assert.deepEqual([sum(b=>b.pages),sum(b=>b.components),sum(b=>b.checks),sum(b=>b.before.unknown),sum(b=>b.live_selections)],
  [71,2225,3210,3158,8]);
const fontDir=process.env.FILM_FONTS||"C:/Windows/Fonts";
const fonts={Body:"NotoSansSC-VF.ttf",Headline:"NotoSerifSC-VF.ttf",DIN:"bahnschrift.ttf"};
fs.mkdirSync(out("frames"),{recursive:true});
const still=n=>out("frames/f"+pad(n,4)+".png");
const srt=cues.map(([a,s],i)=>(i+1)+"\n"+time(a)+" --> "+time(cues[i+1]?.[0]??duration)+"\n"+s).join("\n\n")+"\n";

async function compose(browser,preview) {
  const data=read(out("captures.json")), verified=read(out("check/evidence.json"));
  assert.equal(verified.version,boards.version);
  const matrix=verified.matrix;
  assert.deepEqual([matrix.baseline.complete,matrix.retry.complete],[3,4]);
  const context=await browser.newContext({offline:true, viewport:{width:1920,height:1080}});
  // In-memory responses are restricted to the local fonts and our own frames.
  const base="https://studio.invalid/";
  const issues=[];
  await context.route("**/*",route=>{
    const url=route.request().url(), name=url.slice(base.length);
    if(url.startsWith(base)) {
      if(name==="")return route.fulfill({contentType:"text/html",body:'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><body></body></html>'});
      if(name==="favicon.ico")return route.fulfill({status:204});
      for(const [key,filename] of Object.entries(fonts)) {
        if(name===key+".ttf")return route.fulfill({path:path.join(fontDir,filename),contentType:"font/ttf"});
      }
      if(/^macro\/(open|end|cover|sheet)-\d{4}\.png$/.test(name)||
        Object.keys(data.shots).some(k=>name===k+".png")) {
        if(!fs.existsSync(out(name))){issues.push("Missing render "+name);return route.abort();}
        return route.fulfill({path:out(name)});
      }
    }
    issues.push("Unexpected request: "+url);
    return route.abort();
  });
  const page=await context.newPage();
  page.on("pageerror",e=>issues.push(e.message));
  await page.goto(base);
  await page.evaluate(install,{data,boards,matrix,cues});
  const paint=async (n,file)=>{
    const b64=await page.evaluate(n=>window.renderFrame(n),n);
    fs.writeFileSync(file,Buffer.from(b64,"base64"));
  };
  await paint(-1,out("contest-cover.png"));
  fs.writeFileSync(out("contest.srt"),srt);
  if(preview) {
    const seconds=value("at","").split(",").filter(Boolean);
    const picks=seconds.length?seconds.map(Number):cues.map(c=>c[0]+2.7);
    for(const s of picks){
      assert(Number.isFinite(s)&&s>=0&&Math.round(s*fps)<total);
      await paint(Math.round(s*fps),out("draft-"+s+".png"));
    }
    console.log("Previewed", picks.length, "stills and cover.");
  } else {
    const from=Number(value("start",0)), to=Number(value("stop",total));
    assert(Number.isInteger(from)&&Number.isInteger(to)&&from>=0&&from<to&&to<=total);
    for(let f=from;f<to;f++) {
      await paint(f,still(f));
      if(f%125===0)console.log("Painted",f,"/",total);
    }
  }
  assert.deepEqual(issues,[]);
  await context.close();
}

const reference=["-framerate",String(fps),"-start_number","0","-i","frames/f%04d.png"];
const bt709="scale=1920:1080:in_range=full:out_range=tv:out_color_matrix=bt709:flags=bicubic+accurate_rnd,format=yuv420p";
const fixedFiles=[
  "demo/corners.study.html","demo/thresholds.html","demo/marginal.study.html","demo/walkthrough-evidence.json",
  "demo/agent.html","demo/agents.html","docs/agent-session.json","docs/board-benchmark.json",
  "demo/film/studio.py","demo/film/resistor.py","demo/film/sheet.py","demo/film/capture.cjs",
  "demo/lab-notes.html","docs/bank-review.json","docs/closed-loop.json","docs/divider-boards.json",
  "scripts/lab_notes.html","demo/film/plates.cjs","demo/record_contest.cjs"
];
const queue=[
  ["open",0,5],["tolerance",5,12],["trial",17,9],["sheet",26,6],["selection",32,20],
  ["source",52,15],["banks",67,16],["simulation",83,14],["decision",97,10],["checks",107,6],["end",113,7]
];
function runFF(params) {
  const r=spawnSync(ff,["-hide_banner","-xerror","-nostdin","-y",...params],
    {...run,cwd:path.resolve(root)});
  assert.equal(r.status,0,r.error?.message||r.stderr.slice(-2500));
  return r;
}
function produce() {
  assert.equal(fs.readFileSync(out("contest.srt"),"utf8"),srt);
  for(let i=0;i<total;i++)assert.ok(fs.existsSync(still(i)), "Missing frame "+i);
  // A keyframe at each subtitle makes chapter and transcript seeking immediate.
  runFF(["-loglevel","error","-threads","4",...reference,"-an","-vf",bt709,
    "-frames:v",String(total),"-c:v","libx264","-threads","5","-preset","slow","-crf","15",
    "-pix_fmt","yuv420p","-colorspace","bt709","-color_trc","bt709","-color_primaries","bt709",
    "-force_key_frames",cues.map(([s])=>s).join(","),"-movflags","+faststart","contest.mp4"]);
  console.log("Encoded silent H.264. Checking both regions of every decoded frame.");
  verify();
}
function verify() {
  const movie=out("contest.mp4");
  assert.equal(fs.readFileSync(out("contest.srt"),"utf8"),srt);
  const check=runFF(["-threads","4","-i","contest.mp4","-progress","pipe:1","-nostats","-f","null","-"]);
  assert.match(check.stderr,/Video: h264.*1920x1080.*25 fps/);
  assert.doesNotMatch(check.stderr,/Audio:/);
  assert.match(check.stdout,/frame=3000[\r\n]/);
  // The lower 178 px contain only the live background and one whole subtitle.
  // Compare the final encoded frames against the lossless compositor output.
  const compare=[
    "[0:v]split[mt][mb]", "[1:v]"+bt709+",split[rt][rb]",
    "[mt]crop=1920:902:0:0[a]","[mb]crop=1920:178:0:902[b]",
    "[rt]crop=1920:902:0:0[c]","[rb]crop=1920:178:0:902[d]",
    "[a][c]ssim=stats_file=picture.ssim:shortest=1[upper]",
    "[b][d]ssim=stats_file=caption.ssim:shortest=1[lower]"
  ].join(";");
  runFF(["-loglevel","error","-threads","4","-i","contest.mp4","-threads","4",...reference,
    "-filter_complex_threads","3","-filter_complex",compare,"-map","[upper]","-map","[lower]","-f","null","-"]);
  function scores(file) {
    const lines=fs.readFileSync(out(file+".ssim"),"utf8");
    const v=Array.from(lines.matchAll(/n:(\d+).*?All:([0-9.]+)/g),([,f,x],i)=>{
      assert.equal(Number(f),i+1);return Number(x);
    });
    assert.equal(v.length,total);
    return (source,start,len)=>{
      const span=v.slice(start*fps,(start+len)*fps), min=Math.min(...span);
      assert.equal(span.length,len*fps);
      assert(min>.98,source+" alignment: "+min);
      return {source,at_s:start,length_s:len,frames:span.length,
        min_ssim:min,mean_ssim:Number((span.reduce((a,b)=>a+b,0)/span.length).toFixed(6))};
    };
  }
  const photo=scores("picture"), captions=scores("caption");
  const sourceHash=file=>createHash("sha256").update(fs.readFileSync(file,"utf8").replace(/\r\n/g,"\n")).digest("hex");
  const evidence={
    version:boards.version,duration_s:duration,fps,frames:total,caption_count:cues.length,
    sources_lf:Object.fromEntries(fixedFiles.map(f=>[f,sourceHash(f)])),
    archive_only:["demo/margin-sentinel-v0.9.mp4","demo/margin-sentinel-agent.mp4"],
    sha256:{main:sha("demo/margin-sentinel-v0.9.mp4"),agent:sha("demo/margin-sentinel-agent.mp4"),
      contest:sha(movie),cover:sha(out("contest-cover.png")),srt_lf:sha(out("contest.srt"))},
    reference:"Lossless composed PNG frames, converted to limited-range BT.709 YUV420p before SSIM",
    picture:[photo("main",0,17),photo("trial",17,9),photo("main",26,26),
      photo("agent",52,45),photo("closing",97,23)],
    shots:queue.map(row=>photo(...row)), captions:captions("bottom",0,duration),
    subtitle_spans:cues.map(([start],i)=>captions("cue"+pad(i+1),start,(cues[i+1]?.[0]??duration)-start))
  };
  fs.writeFileSync(out("contest-evidence.json"),JSON.stringify(evidence,null,2)+"\n");
  console.log("Verified",total,"picture and subtitle frames.",evidence.captions.min_ssim,sha(movie));
}

async function main() {
  if(opt("verify-render"))return verify();
  if(opt("encode"))return produce();
  const preview=opt("preview");
  if(!opt("reuse"))
    console.log(execFileSync(py,["scripts/quickcheck.py","--out",out("check")],run).trim());
  const options={executablePath:process.env.CHROME_PATH,headless:true};
  if(!opt("reuse")) {
    const source=await chromium.launch(options);
    try {await capture(source,root);} finally {await source.close();}
  }
  if(opt("capture"))return;
  const browser=await chromium.launch({...options,args:["--disable-gpu"]});
  try {await compose(browser,preview);} finally {await browser.close();}
  if(!(preview||opt("paint-only")))produce();
}
main().catch(e=>{console.error(e);process.exitCode=1;});
