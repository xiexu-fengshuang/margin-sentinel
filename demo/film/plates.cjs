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
    type("已实现    /    公差复算、图纸定位、手册核验",115,246,36,{color:"#a8e6cf",weight:490});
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

  function priority() {
    head("05","先补哪一路","合成网表    /    电压均为假设");
    title("两路各能补齐四项检查",108,292,84);
    const p=step(t,69.22,70.22);
    const y=lerp(524,747,p);
    const rows=[data.attempts[1],data.attempts[0]];
    for(const [i,row] of rows.entries()){
      const cy=524+i*223;
      const color=ink;
      line(116,cy-106,1804,cy-106,"#c5d2cf",2);
      num(row.net,116,cy+37,98,{weight:490,color});
      num(row.assumed_volts+" V",805,cy+33,75,{weight:450,color,align:"right"});
      for(let j=0;j<row.sole;j++)dot(970+j*74,cy,17,color,3.5);
      type(i?"宿主按约定改选":"模型提议",1804,cy+25,57,
        {weight:500,align:"right",color:(i?p:1-p)>.5?accent:graphite});
    }
    const x=1288;
    line(x-34,y,x+34,y,accent,5);
    line(x+15,y-17,x+34,y,accent,5);line(x+15,y+17,x+34,y,accent,5);
  }

  function probe() {
    const bus=t>=78.35;
    head("05","单独补录","每次从同一份初审开始");
    const x=111, y=237;
    const marks=plate(bus?"bus":"logic",x,y,1172);
    const a=point(marks.logic,.48,.66), b=point(marks.bus,.48,.66);
    fade(step(t,73,73.38)*(1-step(t,79,79.53)),()=>mouse(glide(a,b,step(t,77.48,78.29)),78.35));
    const color=bus?accent:ink;
    type(bus?"BUS      52 V":"VLOGIC      5 V",1382,367,57,{font:number,weight:510});
    num(bus?"2":"4",1366,623,246,{weight:430,color});
    title(bus?"项违规":"项通过",1535,617,75,{weight:620,color});
    type("另有 5 项待确认",1384,753,45,{color:graphite,weight:430});
  }


  function parts() {
    const candidate=t>=88;
    head("06",t>=93?"分别判定":candidate?"换料假设":"原方案",
      t>=93?"九项检查    /    各取最坏工况":"合成网表    /    BUS  52 V    ·    仅画两支路",true);
    if(t>=93) {
      const rows=[
        [data.bySeverity,"原方案",data.bySeverity.violation+" 项违规",ember],
        [data.proposal,"候选方案",data.proposal.pass+" 项通过",snow]
      ];
      for(const [i,[s,name,result,c]] of rows.entries()){
        const y=365+i*329;
        type(name,118,y+20,65,{weight:510,color:snow});
        const total=s.pass+s.critical+s.violation;
        for(let j=0;j<total;j++){
          const x=574+j*82, a=93+.04*j+.15*i;
          fade(step(t,a,a+.34),()=>{
            if(j<s.violation){
              line(x-20,y-20,x+20,y+20,ember,7);
              line(x-20,y+20,x+20,y-20,ember,7);
            }else if(j<s.violation+s.critical){
              ctx.save();ctx.translate(x,y);ctx.rotate(Math.PI/4);ctx.strokeStyle="#ddb974";
              ctx.lineWidth=5;ctx.strokeRect(-17,-17,34,34);ctx.restore();
            }else dot(x,y,21,snow,5);
          });
        }
        title(result,1805,y+30,82,{weight:610,align:"right",color:c});
      }
      type("另有 1 项临界、6 项通过",1517,484,35,{color:soft,align:"center"});
      line(116,546,1805,546,"#66675f");
      return;
    }
    const x1=294,x2=675, top=319,bottom=704;
    const p=step(t,83,83.74);
    num("BUS",113,249,52,{color:snow});num("52 V",800,251,62,{align:"right",color:snow});
    line(122,top,800,top,snow,4);dot(122,top,10,snow);
    num("GND",113,795,42,{color:soft});
    line(122,bottom,800,bottom,snow,4);dot(122,bottom,10,snow);
    const active=candidate?snow:ember;
    const mid=505;
    for(const [i,x] of [x1,x2].entries()){
      const d=i?82:18;
      dot(x,top,10,snow);dot(x,bottom,10,snow);
      line(x,top,x,lerp(top,mid-d,p),snow,4);
      line(x,bottom,x,lerp(bottom,mid+d,p),snow,4);
      fade(step(t,83.42,83.87),()=>{
        if(i){
          ctx.strokeStyle=active;ctx.lineWidth=6;ctx.strokeRect(x-33,mid-d,66,2*d);
        }else{
          for(const k of [-d,d])line(x-69,mid+k,x+69,mid+k,active,7);
        }
        num(i?"R1":"C1",x+98,mid+17,49,{color:active,weight:550});
      });
    }
    const selected=candidate?data.candidate:data.original;
    for (const [i,id] of ["voltage:filter","power:bleed"].entries()) {
      const entry=selected.find(r=>r.id===id);
      const y=292+i*333;
      type(i?"R1    功率":"C1    耐压",1012,y,49,{color:snow});
      const k=candidate ? .8+.2*step(t,88,88.5):step(t,83+i*.13,83.68+i*.13);
      function pair(row,a,tone) {
        fade(a,()=>{
          num(row.limit,1011,y+171,74,{color:snow,weight:410});
          num(row.ratio_text,1814,y+171,123,{color:tone,align:"right",spacing:-4});
        });
      }
      pair(entry,k,active);
    }
    line(1012,543,1805,543,"#686960");
  }

  function models() {
    const second=t>=102, complete=matrix[second?"retry":"baseline"].complete;
    head("07","四模型复核",second?"第二轮    /    仅在弃答后换序":"第一轮    /    弃答即停");
    type("流程完成数",118,314,47,{color:graphite});
    num(complete,95,645,355,{weight:430,spacing:-13});
    num("/ 4",323,642,155,{weight:350,color:graphite});
    type(second?"第 10 行确认为 6 V":"LFM 未选择原文行",118,786,45,{weight:440});
    const names=["LFM2.5","Granite 4.0","Qwen2.5","SmolLM2"];
    const sizes=["1.2B","1B","1.5B","1.7B"];
    for (const [j,name] of names.entries()){
      const y=319+j*158, bad=!second&&j===0;
      line(798,y-90,1805,y-90,"#bbb8ae",2);
      num(name,799,y+12,63,{weight:490});
      num(sizes[j],1266,y+10,46,{weight:420,color:graphite});
      type(bad?"弃答":j===0?"复核后完成":"完成",1806,y+9,47,
        {weight:520,align:"right",color:bad?accent:ink});
    }
    const confirm=step(t,102,103.2);
    if(second)line(1562,365,1562+244*confirm,365,accent,4);
  }

  function pages(){
    head("08","公开工程复验","嘉立创 EDA 专业版    4.1.128");
    const sum=key=>boards.cases.reduce((n,b)=>n+key(b),0);
    const fmt=v=>v.toLocaleString("en-US");
    num(sum(b=>b.pages),90,501,322,{weight:435,spacing:-20});
    title("页",433,494,89);
    type(fmt(sum(b=>b.components))+" 个器件",117,649,49);
    type("抽查 "+sum(b=>b.live_selections)+" 处器件定位",116,756,45,{color:graphite});
    const x=[725,1242,1505,1802];
    function row(cols,y,heading=false,bold=false){
      for(const [j,s] of cols.entries()){
        const options={align:j?"right":"left",weight:bold?610:heading?470:460,color:heading?graphite:ink};
        if(heading)type(s,x[j],y,37,options);else num(s,x[j],y,54,options);
      }
    }
    row(["工程","页数","检查项","初始待确认"],265,true);
    line(725,299,1804,299,ink,3);
    for(const [i,r] of boards.cases.entries()){
      const y=378+102*i;
      fade(step(t,107+i*.10,107.4+i*.10),()=>row([r.case,r.pages,fmt(r.checks),fmt(r.before.unknown)],y));
    }
    line(725,736,1804,736,ink,3);
    row(["合计",sum(b=>b.pages),fmt(sum(b=>b.checks)),fmt(sum(b=>b.before.unknown))],828,false,true);
  }

  function renderScene(){
    if(t<17)tolerance();
    else if(t<26)trial();
    else if(t<52)project();
    else if(t<57)unmapped();
    else if(t<67)sourceCheck();
    else if(t<73)priority();
    else if(t<83)probe();
    else if(t<97)parts();
    else if(t<107)models();
    else pages();
  }

  const cuts=[
    // Timeline positions are the first clean frames, so a chapter jump never lands on a dissolve.
    [5,13],[13.88,7],[17,8],[26,15],[32,11],[36,10],[52,13],[57,11],
    [67,8],[73,8],[83,14],[93,8],[97,11],[107,8],[113,16]
  ];
  const buffer=document.createElement("canvas");
  buffer.width=W;buffer.height=H;
  const memory=buffer.getContext("2d");
  const reversed=s=>s<5||s>=26&&s<32||s>=52&&s<57||s>=83&&s<97||s>=113;

  async function picture(frame,opacity=1) {
    const cover=frame<0;
    t=Math.max(0,frame/25);
    const sheet=t>=26&&t<32;
    const photo=t<5||t>=113;
    const night=t>=52&&t<57||t>=83&&t<97;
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
      if([52,57,83,97].includes(end)) {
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
      const report=!inverse&&!reversed(end)||end===93;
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
