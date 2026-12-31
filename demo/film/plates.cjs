"use strict";

// Executed in a local Playwright page. All coordinates refer to the 1920 x 1080 master.
module.exports = async function install({data, boards, matrix, cues}) {
  const canvas = document.createElement("canvas");
  const W = canvas.width = 1920, H = canvas.height = 1080;
  const ctx = canvas.getContext("2d", {alpha:false, willReadFrequently:true});
  ctx.imageSmoothingQuality = "high";
  const ink = "#132627", paper = "#f3f6f5", dark = "#102828", snow = "#f9fcfb";
  const accent = "#af3730", ember = "#ff8d79", graphite = "#506262", soft = "#b6cac5";
  const sans = "Body", serif = "Body", number = "DIN", mono = "Consolas, monospace";
  const images = {};
  async function load(src) {
    const img = new Image();
    img.src = src;
    await img.decode();
    return img;
  }
  const assets = {...Object.fromEntries(Object.keys(data.shots).map(k => [k, k+".png"])),
    cover:"macro/cover-0000.png"};
  await Promise.all(Object.entries(assets).map(async ([key, url]) => { images[key] = await load(url); }));
  for (const [name, weight] of [[sans,"100 900"], [serif,"200 900"], [number,"300 700"]]) {
    const face = new FontFace(name, 'url("' + name + '.ttf")', {weight});
    document.fonts.add(await face.load());
  }
  await document.fonts.ready;
  const clamp = n => Math.max(0, Math.min(1, n));
  function step(t, begin, end) {
    const x = clamp((t-begin)/(end-begin));
    return x*x*(3-2*x);
  }
  function lerp(a,b,t) {return a+(b-a)*t;}
  function box(x,y,w,h,c) {
    ctx.fillStyle=c; ctx.fillRect(x,y,w,h);
  }
  function line(x0,y0,x1,y1,c=ink,w=2) {
    ctx.beginPath();ctx.lineWidth=w;ctx.strokeStyle=c;ctx.moveTo(x0,y0);ctx.lineTo(x1,y1);ctx.stroke();
  }
  function dot(x,y,r,c,stroke=0) {
    ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI);
    if(stroke){ctx.strokeStyle=c;ctx.lineWidth=stroke;ctx.stroke();}
    else {ctx.fillStyle=c;ctx.fill();}
  }
  function fade(a,draw) {
    if(a<=0)return;
    ctx.save();ctx.globalAlpha*=clamp(a);draw();ctx.restore();
  }
  let t;
  function type(str,x,y,px,opts={}) {
    const {color=ink,font=sans,weight=500,align="left",spacing=0,max=1810} = opts;
    const s=String(str);
    ctx.font=weight+" "+px+"px "+font+", "+sans+", sans-serif";
    ctx.letterSpacing=spacing+"px";
    ctx.textBaseline="alphabetic";ctx.textAlign=align;ctx.fillStyle=color;
    const size=ctx.measureText(s);
    const tr=ctx.getTransform();
    if(size.width>max+1 || (x-size.actualBoundingBoxLeft)*tr.a+tr.e < -1 ||
       (x+size.actualBoundingBoxRight)*tr.a+tr.e>W+1 || (y-size.actualBoundingBoxAscent)*tr.d+tr.f<0 ||
       (y+size.actualBoundingBoxDescent)*tr.d+tr.f>H)throw Error("Text out of bounds at "+t+": "+s+" "+size.width+" > "+max);
    ctx.fillText(s,x,y,max);
    return size.width;
  }
  const num = (s,x,y,px,o={}) => type(s,x,y,px,{font:number,weight:450,...o});
  const title = (s,x,y,px,o={}) => type(s,x,y,px,{font:serif,weight:650,...o});
  function targetsOf(key,x,y,width,height=Infinity) {
    const m=data.shots[key],k=Math.min(width/m.width,height/m.height);
    const targets={};
    for(const [id,rect] of Object.entries(m.marks)){
      targets[id]={x:x+rect.x*k,y:y+rect.y*k,w:rect.w*k,h:rect.h*k};
    }
    return targets;
  }
  function plate(key,x,y,width,height=Infinity) {
    const m=data.shots[key],k=Math.min(width/m.width,height/m.height);
    ctx.drawImage(images[key],x,y,m.width*k,m.height*k);
    return targetsOf(key,x,y,width,height);
  }
  function point(rect,u=.73,v=.63){return [rect.x+u*rect.w,rect.y+v*rect.h];}
  function glide(a,b,u){return a.map((v,i)=>lerp(v,b[i],u));}
  function mouse([x,y],when) {
    const k=1-.18*(step(t,when-.1,when)-step(t,when,when+.14));
    ctx.save();ctx.translate(x,y);ctx.scale(k,k);
    const p=new Path2D("M0 0L1 46L13 34L23 54L31 50L21 30L39 29Z");
    ctx.lineJoin="round";ctx.lineWidth=6;ctx.strokeStyle="#fff";ctx.stroke(p);
    ctx.fillStyle="#161715";ctx.fill(p);ctx.restore();
  }
  function head(part,topic,source,black=false) {
    const color=black?snow:ink;
    num(part,112,108,38,{weight:550,color:black?ember:accent,spacing:1});
    line(184,94,247,94,black?soft:graphite,2);
    type(topic,276,108,36,{color,weight:560,spacing:2});
    type(source,1806,107,30,{color:black?soft:graphite,align:"right",weight:430,spacing:1});
  }
  function logo(x,y) {
    ctx.save();ctx.translate(x,y);
    ctx.save();ctx.translate(0,-58);ctx.scale(2.25,2.25);
    ctx.strokeStyle="#a8e6cf";ctx.lineWidth=2.5;ctx.lineJoin="round";
    ctx.stroke(new Path2D("M2 24V10l6-4 9 11 9-11 6 4v14l-6 3V15M8 15v12l-6-3 M13 21l4 5 4-5"));
    ctx.restore();
    type("裕量哨兵",102,0,49,{color:snow,weight:630,spacing:4});
    ctx.restore();
  }
  function shade(x,y,dx,dy,stops) {
    const g=ctx.createLinearGradient(x,y,dx,dy);
    for(const [at,c] of stops)g.addColorStop(at,c);
    box(0,0,W,H,g);
  }
  function opening(cover=false) {
    shade(5,0,1020,0,[[0,"#071c1cee"],[.48,"#081b1bd6"],[1,"#07171600"]]);
    if(!cover)shade(0,769,0,1080,[[0,"#0000"],[.8,"#030403cf"],[1,"#050604ed"]]);
    logo(112,138);
    num("49",100,573,348,{weight:475,color:snow,spacing:-14});
    num("V",478,573,174,{weight:350,color:"#a8e6cf"});
    title("为什么越限？",112,728,100,{weight:600,color:snow,spacing:-2,max:680});
    if(cover) {
      num("R1     /     10 kΩ     ±5%     /     250 mW",118,951,44,{weight:400,color:"#d4e2e0",spacing:1});
    } else {
      type("嘉立创 EDA 原理图审查",116,210,36,{weight:450,color:snow,spacing:1});
      type("三维示意",116,829,28,{weight:460,color:"#dddcd5",spacing:2});
    }
  }
  function closing() {
    shade(0,0,1160,0,[[0,"#071c1ced"],[.65,"#081b1bb6"],[1,"#07171600"]]);
    shade(0,777,0,1080,[[0,"#0000"],[.79,"#070706df"],[1,"#070706ee"]]);
    logo(112,141);
    type("已实现    /    审查、图纸定位、AI 仿真复核",115,246,36,{color:"#a8e6cf",weight:490});
    title("本机复验",109,404,83,{color:snow,weight:630});
    type("下载源码 ZIP，解压后打开 index.html",115,503,42,{color:snow,weight:450});
    fade(step(t,113.18,113.8),()=>{
      type("在项目根目录运行     /     Python 3.10+",115,634,34,{color:"#dddcd5",weight:420});
      type("python scripts/quickcheck.py",112,705,45,{color:snow,weight:500,font:mono,max:848});
    });
    type("github.com/xiexu-fengshuang/margin-sentinel",115,855,36,{color:snow,font:number,weight:400});
  }


  function powerReading(voltage,ratio,over) {
    num(voltage,108,292,126,{spacing:-4,weight:470});
    type("功率占用",1392,277,34,{align:"right",color:graphite});
    num(ratio,1806,289,102,{align:"right",color:over?accent:ink,weight:470});
  }

  function tolerance() {
    head("01","电阻公差","合成示例     /     R1     ·     49 V");
    if (t >= 13.88) {
      const selected=t>=14.92;
      powerReading("49 V","101.1%",true);
      const marks=plate(selected?"corner":"nominal",112,431,1696);
      const cursor=glide([1390,595],point(marks.worst,.80,.65),step(t,13.92,14.84));
      fade(step(t,13.92,14.2),()=>mouse(cursor,14.92));
      return;
    }
    // The needle is driven by P = U²/R. It crosses the 250 mW tick at 9,604 ohms.
    const p=step(t,11.00,12.32);
    const r=10000-500*p, watts=49*49/r*1000;
    const over=watts>=250, colour=over?accent:ink;
    const toX=v=>140+(v-230)*(1640/30);
    const x=toX(watts),limit=toX(250);
    type(p===0?"标称阻值":p===1?"阻值下偏 5%":"阻值下降",116,255,39,{color:graphite});
    type("功率占用 "+(watts/2.5).toFixed(1)+"%",1800,255,39,{align:"right",color:colour});
    const value=p===0?"10":p===1?"9.5":(r/1000).toFixed(2);
    const rw=num(value,103,441,194,{weight:460,spacing:-7});
    num("kΩ",136+rw,441,85,{weight:420});
    type("P = U² / R",858,409,52,{align:"center",font:number,weight:410,color:graphite});
    num(watts.toFixed(1),1619,441,194,{align:"right",weight:470,color:colour,spacing:-6});
    num("mW",1643,441,86,{weight:420,color:colour});
    const y=683;
    // Calibrated one-milliwatt scale. The red engraved line never moves.
    const reveal=step(t,5.02,5.84);
    box(140,620,1640,68,"#e2e9e6");
    box(limit,620,1780-limit,68,"#eed9d0");
    line(140,y,1780,y,"#736f65",2);
    for(let j=0;j<=150;j++) {
      const pos=toX(230+j*.2);
      line(pos,y,pos,y-(j%25===0?63:j%5===0?37:17),j>=100?accent:graphite,j%5===0?2.5:1.4);
    }
    for(let j=230;j<=260;j+=5)
      num(j,toX(j),752,39,{align:"center",weight:j===250?610:410,color:j===250?accent:graphite});
    num("250 mW",limit,557,44,{weight:580,color:accent,align:"center"});
    line(limit,573,limit,698,accent,4);
    if (p>0) {
      const first=toX(240.1);
      line(first,602,first,675,graphite,3);
      line(first,596,x,596,colour,3);
    }
    // The pointer locks onto the initial reading before moving with the tolerance.
    fade(reveal,()=>{
      const y0=595-47*(1-reveal);
      ctx.fillStyle=colour;
      ctx.beginPath();ctx.moveTo(x-17,y0-32);ctx.lineTo(x+17,y0-32);ctx.lineTo(x,y0+10);ctx.fill();
      line(x,y0-24,x,693,colour,5);
    });
  }

  function trial() {
    head("02","电压试算","合成示例     /     R1     ·     9.5 kΩ");
    const key=t<17.84?"start49":t<21.48?"try48":t<22.55?"difference":"boundary";
    const boundary=key==="boundary", start=key==="start49", direct=boundary||key==="difference";
    const result=start?"101.1%":boundary?"100.0%":"97.0%";
    const heading=start?"49 V":boundary?"≈ "+data.threshold.toFixed(3)+" V":"48 V";
    powerReading(heading,result,start||boundary);
    const width=1348, x=(W-width)/2;
    const marks=plate(key,x,330,width);
    const focus=direct?point(marks.press,.79,.6):point(marks.volts,.31,.60);
    if(!direct){
      const mode=point(marks.mode,.71,.60);
      const from=point(targetsOf("corner",112,431,1696).worst,.80,.65);
      const pos=glide(glide(from,focus,step(t,17,17.72)),mode,step(t,20.74,21.39));
      mouse(pos,t<20?17.84:21.48);
    } else {
      const mode=point(targetsOf("try48",x,330,width).mode,.71,.60);
      const pos=glide(mode,focus,step(t,21.48,22.48));
      fade(1-step(t,22.94,23.24),()=>mouse(pos,22.55));
    }
  }

  function project() {
    if(t<36) {
      head("03","切换工况","自建工程     /     C1    ·    100 nF");
      const high=t>=34.24;
      title("电容耐压",110,319,90);
      num(high?"52 V":"36 V",1806,326,137,{weight:460,align:"right",color:high?accent:ink});
      const mark=plate(high?"high":"low",125,429,1690);
      fade(1-step(t,34.64,35.2),()=>mouse(glide(point(mark.low,.80,.53),point(mark.high,.80,.53),step(t,33.16,34.16)),34.24));
      return;
    }
    const frame=Math.round((t-46.64)*25),wide=frame>=0,changed=t>=42,res=t>=48.48;
    const z=step(frame,0,14);
    const key=res?"res":frame>=14?"wide":changed?"swap":"cap";
    head("03",frame>=7?"图纸反查":changed?"候选复验":"器件定位",data.title+"      /      52 V");
    // All in-between shots are the actual report's 560 ms SVG zoom.
    const map=frame>0&&frame<14?"zoom"+frame:key+"Map";
    const expanded=data.shots.wideMap;
    const width=lerp(1056,Math.min(1110,717*expanded.width/expanded.height),z);
    const pins=plate(map,lerp(109,110,z),lerp(238,167,z),width);
    const cap=point(pins.cap,.5,.5);
    const toggle=point(targetsOf("swapMap",109,238,1056).full,.66,.65);
    fade(1-step(frame,0,6),()=>{
      const control=plate(changed?"to":"from",1281,202,423);
      type(changed?"C1 候选耐压":"C1 额定耐压",1287,405,43,{weight:540});
      num(changed?"80 V":"50 V",1276,590,180,{weight:430,spacing:-7});
      line(1287,655,1800,655,"#b3c0bd",2);
      type("耐压占用",1287,748,35,{weight:420,color:graphite});
      num(changed?"65.0%":"104.0%",1805,756,78,{weight:530,align:"right",color:changed?ink:accent});
      if(!wide) {
        const target=point(control.option,.82,.62);
        const arrive=glide([cap[0]+42,cap[1]+31],target,step(t,40.59,41.90));
        const leave=glide(target,toggle,step(t,45.68,46.52));
        fade(step(t,40.45,40.73)*(1-step(t,42.46,42.75))+step(t,45.36,45.69),()=>mouse(changed?leave:arrive,t>45?46.64:42));
      }
    });
    if(wide) {
      fade(step(frame,6,14),()=>{
        plate(res?"resInfo":"wideInfo",1063,263,690);
        const target=res?data.targets.gge2:data.targets.gge1;
        type("X "+target.x+"     Y "+target.y,1072,767,43,{font:number,color:graphite});
      });
      const follow=glide(toggle,point(pins.cap),step(frame,0,14));
      const next=frame<14?follow:glide(follow,point(pins.resistor,.5,.5),step(t,47.28,48.4));
      fade(1-step(t,48.9,49.4),()=>mouse(next,t<47.4?46.64:48.48));
    }
  }

  function unmapped() {
    head("04","模型与手册","合成网表    /    本机 Qwen2.5 1.5B    +    MCP",true);
    const total=data.missing.reduce((n,r)=>n+r.sole,0);
    num(total,88,608,476,{color:snow,weight:390});
    title("项待确认",386,594,89,{color:snow,weight:590});
    type("三路电压留空",122,763,45,{color:soft,weight:460,spacing:5});
    // One hollow dot for each check that needs only this voltage.
    for(const [i,row] of data.attempts.entries()){
      const y=316+194*i, start=52+i*.24;
      num(row.net,891,y+20,58,{weight:470,color:snow});
      line(1173,y,1173+505*step(t,start,start+.9),y,"#94968e",2.4);
      for(let j=0;j<row.sole;j++){
        fade(step(t,start+.11*j,start+.11*j+.48),()=>{
          const x=1245+j*119;
          dot(x,y,23,dark);dot(x,y,19,ember,4);
        });
      }
      fade(step(t,start+.56,start+1.14),()=>type(row.sole+" 项",1806,y+15,39,{align:"right",color:snow}));
    }
  }

  function sourceCheck() {
    const correct=t>=62;
    const mark=step(t,correct?62.16:57.29,correct?63.14:58.22);
    head("04","手册核对","IP5306    /    输入供电 VIN");
    type(correct?"回查原文":"模型回答",118,319,46,{color:graphite});
    num(correct?"6":"5.5",102,594,285,{weight:460,color:correct?ink:accent,spacing:-11});
    num("V",correct?288:484,594,117,{weight:420,color:correct?ink:accent});
    fade(step(t,correct?62.8:58.0,correct?63.38:58.62),()=>{
      title(correct?"绝对极限":"推荐工作上限",112,743,71,{color:ink});
    });
    // The document lines, including the two distinct section headings, come from the recorded session.
    line(780,235,780,816,"#b1aea4",2);
    const lines=[8,10,19,23];
    const baseline=[313,446,635,768];
    const idx=correct?1:3;
    for(const [j,row] of lines.entries()) {
      const y=baseline[j], live=(j<2)===correct;
      const color=live?ink:"#73736c";
      num(String(row).padStart(2,"0"),934,y,36,{weight:440,align:"right",color:live?accent:graphite});
      type(data.sources[row],978,y,j%2?51:48,{color,weight:j%2?470:650,max:842});
    }
    const start=correct?0:step(t,61.56,61.96);
    if(start<mark)line(978+748*start,baseline[idx]+31,978+748*mark,baseline[idx]+31,accent,5);
  }

  const audit=data.audit, calls=audit.calls;
  function bankReview(){
    if(t<73) {
      head("05","电容组审查","四个公开工程    /    71 页    ·    供电假设");
      type("可试算的接地电容",112,273,45,{color:graphite});
      const s=audit.summary,progress=step(t,69.28,70.2);
      num(s.before,104,477,152,{weight:430,spacing:-5});
      type("→",417,468,74,{color:graphite});
      num(s.after,552,477,152,{color:"#086654",weight:500,spacing:-5});
      for(const [i,[name,g]] of Object.entries(audit.banks).sort((a,b)=>b[1].after-a[1].after).entries()){
        const y=273+i*155;
        type(name,946,y,40,{weight:550});
        num(g.before+"  →  "+g.after,1806,y,42,{align:"right"});
        box(947,y+29,860,16,"#d8e3e0");
        box(947,y+29,860*g.before/90,16,"#8a9b99");
        box(947+860*g.before/90,y+29,860*(g.after-g.before)*progress/90,16,"#086654");
      }
      line(115,559,819,559,"#b1bfba");
      type("网名  +  多个供电引脚互证",115,667,43,{weight:550});
      type("共筛选 "+s.eligible+" 颗，原判定保留",115,749,37,{color:graphite});
      return;
    }
    head("05","电容组审查","H610    /    供电偏差试算");
    const key=t>=78.36?"bankRise":"bankBase";
    const marks=plate(key,112,223,1696);
    const start=point(marks.base,.55,.72),end=point(marks.rise,.70,.7);
    fade(step(t,76.68,77.05)*(1-step(t,78.81,79.32)),()=>
      mouse(glide(start,end,step(t,77.16,78.27)),78.36));
  }

  function simReview(){
    head("06","负载试验","Codex    /    ngspice 47    ·    理想直流模型",true);
    if(t<88){
      const a=138,x=474,x2=807,m=495,top=248,bt=761;
      const trace=(x0,y0,x1,y1,color=snow)=>line(x0,y0,x1,y1,color,4);
      num("+5 V",a,top+12,47,{color:snow});num("GND",a,bt+13,47,{color:snow});
      trace(278,top,x,top);trace(278,bt,x,bt);trace(x,top,x,bt);
      for(const [y,label] of [[381,"15 kΩ"],[620,"30 kΩ"]]){
        box(x-28,y-64,56,128,snow);box(x-24,y-60,48,120,dark);
        num(label,x-59,y+15,45,{align:"right",color:snow});
      }
      dot(x,m,9,snow);
      const p=step(t,83.22,83.82);
      trace(x,m,lerp(x,x2,p),m,"#a8e6cf");
      fade(p,()=>{
        trace(x2,m,x2,bt,"#a8e6cf");trace(x,bt,x2,bt,"#a8e6cf");
        box(x2-28,556,56,128,"#a8e6cf");box(x2-24,560,48,120,dark);
        num("100 kΩ",x2,461,44,{align:"center",color:"#a8e6cf"});
      });
      type("RA6E2    /    USB_VBUS",1010,320,47,{color:soft});
      type("保留空载电压的",1010,461,61,{color:snow,weight:550});
      num("95%",996,676,209,{color:"#a8e6cf",weight:465});
      type("演示目标   ·   标称与四个公差角",1010,784,40,{color:soft});
      return;
    }
    for(const [j,[txt,x]] of [["原阻值",113],["最差角",968],["目标下限",1440],["结果",1803]].entries())
      type(txt,x,254,35,{color:soft,align:j?"right":"left"});
    line(113,295,1805,295,"#72938b");
    for(const [i,c] of calls.slice(0,4).entries()){
      const y=399+i*142;
      fade(step(t,88+i*.25,88.44+i*.25),()=>{
        num(c.name,112,y,60,{color:snow});
        num(c.min_v.toFixed(4)+" V",968,y,58,{color:snow,align:"right"});
        num(c.target_v.toFixed(4)+" V",1440,y,58,{color:soft,align:"right"});
        type(c.ok?"达到":"不足",1803,y,49,{align:"right",color:c.ok?"#a8e6cf":ember});
      });
    }
  }

  function decision(){
    const key=t<97?"runBase":t<102?"runWin":t<104.58?"runNear":"runWin";
    head("07","两臂同步缩放","RA6E2    /    MCP 调用记录回放");
    const marks=plate(key,124,164,1672);
    const press=(a,b,when)=>{
      fade(step(t,when-1.55,when-1.28)*(1-step(t,when+.28,when+.67)),()=>
        mouse(glide(point(marks[a]),point(marks[b]),step(t,when-1.23,when-.06)),when));
    };
    press("before","after",97);
    press("after","neighbor",102);
    press("neighbor","after",104.58);
  }

  function conclusion(){
    head("08","独立复核","四个公开工程    /    12 档 × 5 工况");
    type("Codex 发起仿真",115,310,48,{color:graphite});
    num(calls.length,105,566,232,{spacing:-5});
    type("次",270,560,62);
    type("程序另行穷举 48 个方案",115,704,45,{weight:540});
    type("按电压、额定功率和电流核对",115,782,36,{color:graphite});
    for(const [i,c] of calls.slice(0,4).entries()){
      const y=346+i*143,ans=audit.answer[c.name];
      if(!i){
        type("工程",884,235,35,{color:graphite});
        type("模型选档",1515,235,35,{align:"right",color:graphite});
        type("穷举",1802,235,35,{align:"right",color:graphite});
      }
      line(884,y-72,1802,y-72,"#c9d6d2");
      num(c.name,884,y+10,52);
      num(ans+"%",1515,y+10,54,{align:"right"});
      fade(step(t,107.12+i*.12,107.56+i*.12),()=>type("一致",1802,y+6,43,{align:"right",weight:550,color:"#086654"}));
    }
  }
  function renderScene(){
    if(t<17)tolerance();
    else if(t<26)trial();
    else if(t<52)project();
    else if(t<57)unmapped();
    else if(t<67)sourceCheck();
    else if(t<83)bankReview();
    else if(t<93)simReview();
    else if(t<107)decision();
    else conclusion();
  }

  const cuts=[
    // Timeline positions are the first clean frames, so a chapter jump never lands on a dissolve.
    [5,13],[13.88,7],[17,8],[26,15],[32,11],[36,10],[52,13],[57,11],
    [67,8],[73,8],[83,14],[88,8],[93,11],[107,8],[113,16]
  ];
  const buffer=document.createElement("canvas");
  buffer.width=W;buffer.height=H;
  const memory=buffer.getContext("2d");
  const reversed=s=>s<5||s>=26&&s<32||s>=52&&s<57||s>=83&&s<93||s>=113;

  async function picture(frame,opacity=1) {
    const cover=frame<0;
    t=Math.max(0,frame/25);
    const sheet=t>=26&&t<32;
    const photo=t<5||t>=113;
    const night=t>=52&&t<57||t>=83&&t<93;
    box(0,0,W,H,night?dark:paper);
    if(photo) {
      const openingShot=t<5;
      const im=cover?images.cover:await load("macro/"+(openingShot?"open-":"end-")+String(openingShot?frame:frame-2825).padStart(4,"0")+".png");
      ctx.drawImage(im,0,0,W,H);
      fade(opacity,()=>openingShot?opening(cover):closing());
    } else if(sheet) {
      const im=await load("macro/sheet-"+String(frame-650).padStart(4,"0")+".png");
      ctx.drawImage(im,0,0,W,H);
      shade(0,758,0,1080,[[0,"#11100e00"],[.68,"#100f0def"],[1,"#11110ffb"]]);
      fade(opacity,()=>{
        type("工程导出图   /   三维示意",112,103,31,{color:ink});
        fade(step(t,29.70,30.42),()=>{
          type("Board1 / P1",124,411,44,{font:number,weight:450,color:graphite});
          num("C1",111,599,187,{weight:510});
          type("100 nF",131,687,56,{font:number,weight:440});
        });
      });
    } else fade(opacity,renderScene);
  }

  function focus(rect,center,k,alpha) {
    // Trace a single component from the paper to the matrix, then back to the SVG.
    const [cx,cy]=glide(center,point(rect,.5,.5),k);
    const w=lerp(108,rect.w+10,k),h=lerp(108,rect.h+10,k);
    fade(alpha,()=>{
      ctx.beginPath();ctx.roundRect(cx-w/2,cy-h/2,w,h,lerp(54,8,k));
      ctx.lineWidth=4;ctx.strokeStyle=accent;ctx.stroke();
    });
  }
  function followCapacitor() {
    if(t>31.24&&t<32.56) {
      const low=targetsOf("low",125,429,1690).low;
      focus(low,point(low,.5,.5),step(t,31.59,32.06),step(t,31.24,31.61)*(1-step(t,32.12,32.56)));
    }
    if(t>35.22&&t<36.86) {
      const high=targetsOf("high",125,429,1690).high;
      const cap=targetsOf("capMap",109,238,1056).cap;
      focus(high,point(cap,.5,.5),1-step(t,35.5,36.09),step(t,35.22,35.44)*(1-step(t,36.35,36.86)));
    }
  }

  function caption(inverse) {
    const i=cues.findLastIndex(([begin])=>t>=begin);
    type(cues[i][1],960,985,48,{align:"center",weight:530,spacing:.35,max:1704,color:inverse?snow:ink});
  }

  window.renderFrame=async function(frame) {
    const now=Math.max(0,frame/25);
    const cut=cuts.find(([end,len])=>now<end&&frame>Math.round(end*25)-len);
    let inverse=reversed(now);
    if(cut) {
      const [end,len]=cut;
      const next=Math.round(end*25),x=(frame-next+len)/len;
      const p=step(x,0,1);
      // Move the edge of a page across changes of stock. Each side keeps its
      // original contrast, including the same unobscured line of captions.
      if([52,57,83,93].includes(end)) {
        await picture(frame);
        caption(inverse);
        memory.drawImage(canvas,0,0);
        await picture(next);
        t=now;
        caption(!inverse);
        const width=Math.round(W*(1-p)),left=inverse?0:W-width;
        if(width>0)ctx.drawImage(buffer,left,0,width,H,left,0,width,H);
        const edge=inverse?width:left;
        const shadow=ctx.createLinearGradient(edge,0,edge+(inverse?-38:38),0);
        shadow.addColorStop(0,"#18140e26");shadow.addColorStop(1,"#18140e00");
        box(edge,0,inverse?-38:38,H,shadow);
        return canvas.toDataURL("image/png").slice(22);
      }
      // Stagger replacement from top to bottom on report pages. Common type,
      // buttons and the current 49 V reading stay registered without a blank frame.
      const report=!inverse&&!reversed(end);
      await picture(frame,report?1:1-step(x,.09,.56));
      memory.drawImage(canvas,0,0);
      await picture(next,report?1:step(x,.44,.91));
      if(report) {
        const center=lerp(-225,H+225,p);
        // Fade each line to the stock before exposing its replacement. Adjacent
        // engineering values must never be drawn through each other.
        const stock=inverse?dark:paper;
        shade(0,center-225,0,center,[[0,stock+"00"],[1,stock]]);
        const mask=memory.createLinearGradient(0,center,0,center+225);
        mask.addColorStop(0,"#0000");mask.addColorStop(1,"#000");
        memory.save();
        memory.globalCompositeOperation="destination-in";
        memory.fillStyle=mask;memory.fillRect(0,0,W,H);
        memory.restore();
        ctx.drawImage(buffer,0,0);
        if(end===13.88) {
          box(0,0,W,151,paper);
          head("01","电阻公差","合成示例     /     R1     ·     49 V");
        }
        if(end===17) {
          box(0,151,W,175,paper);
          powerReading("49 V","101.1%",true);
        }
      } else fade(1-p,()=>ctx.drawImage(buffer,0,0));
      if(inverse!==reversed(end)) {
        if(p>=.5)inverse=!inverse;
        const c=inverse?dark:paper;
        fade(.36*(1-Math.abs(2*p-1)),()=>shade(0,837,0,1039,[[0,c+"00"],[.5,c],[1,c]]));
      }
    } else await picture(frame);
    t=now;
    if(frame>=0) {
      followCapacitor();
      caption(inverse);
    }
    return canvas.toDataURL("image/png").slice(22);
  };

};
