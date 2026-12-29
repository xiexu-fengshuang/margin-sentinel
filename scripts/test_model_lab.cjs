// Offline DOM regression for the published lab. No downloads or live model are required.
const {JSDOM,VirtualConsole} = require("jsdom");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const errors=[];
const consoleForPage=new VirtualConsole();
consoleForPage.on("jsdomError",e=>errors.push(e.message));
const dom=new JSDOM(fs.readFileSync("demo/model-lab.html","utf8"),
  {runScripts:"dangerously",virtualConsole:consoleForPage});
const doc=dom.window.document;
const get=selector=>doc.querySelector(selector);
const all=selector=>Array.from(doc.querySelectorAll(selector));
const data=JSON.parse(get("#lab-data").textContent);
assert.deepEqual(errors,[]);
assert.match(get("#counts").textContent,/304 次推理请求/);
assert.match(get("#counts").textContent,/独立复问实验 86 次/);
assert.deepEqual(all("#cost tr").map(tr=>Array.from(tr.cells,cell=>cell.textContent)),[
  ["仅用规则","0","6 / 6","0","0","4"],
  ["按章节选行","40","12 / 24","12","0","16"],
  ["全量换序","184","19 / 24","5","0","16"],
  ["按需复问","86","18 / 24","6","0","16"]
]);
assert.match(get("#tradeoff").textContent,/少用 98 次请求.*新增采用 3 项.*漏掉原本能找到的 4 项/);
assert.match(get("#outcome").textContent,/5 V ÷ 6 V = 83.3%临界/);
assert.match(get("#explain").textContent,/工作条件/);
const cells=all("#grid button");
assert.equal(cells.length,40);
assert.equal(all("#methods button").length,5);
let total=0;
for(const [mode,tab] of all("#methods button").entries()){
  tab.click();
  for(const cell of cells){
    cell.click();
    const {part,key}=cell.dataset;
    const sample=data.samples.find(s=>s.part===part);
    const {original:o,paired:p,retry:r}=sample.models[key];
    const value=[o.direct,o.selected_v,o.focus_v,p.applied_v,r.applied_v][mode];
    assert.equal(cell.textContent,value===null?(mode>=3?"待确认":"未选"):value+" V");
    assert.equal(get("#grid button[aria-pressed=true]"),cell);
    assert.equal(get("#modelName").textContent,data.models[key].label);
    assert.equal(get("#name").textContent,sample.name);
    assert.equal(get("#flow .current b").textContent,cell.textContent);
    assert.equal(get("#outcome b").textContent,(mode===4?r:mode===2?o:p).check.severity_label);
    assert(get("#ruleResult").textContent.includes(sample.rules===null?"无唯一可用值":"L"+sample.rulesLine+" · "+sample.rules+" V"));
    assert(get("#hashes").textContent.includes(data.models[key].retryTrace));
    assert.equal(all("#source code").length,sample.lines.length);
    assert.ok(get("#hashes").textContent.includes(data.models[key].sha));
    assert.ok(get("#hashes").textContent.includes(sample.hash));
    assert.doesNotMatch(get("#detail").textContent,/undefined|NaN|null/);
    const votes=mode===4?r.votes:p.votes;
    assert.equal(get("#voteKey").hidden,votes.length===0);
    if(mode===4){
      assert.equal(r.calls,1+2*votes.length);
      if(r.initial==="NONE")assert.match(get("#explain").textContent,/首答 NONE，换序复问/);
      else {
        assert.match(get("#explain").textContent,/未触发复问/);
        assert(all("#evidence .tag").some(n=>n.textContent==="首答 "+r.initial));
        assert.equal(votes.length,0);
      }
    }
    for(const vote of votes){
      const line=all("#evidence .line").find(e=>e.firstChild.textContent==="L"+vote.line);
      assert.equal(line.querySelector("code").textContent,sample.lines[vote.line-1].trim().replace(/\s+/g," "));
      assert.ok(line.querySelector(".tag").textContent.startsWith(vote.pair));
    }
    total++;
  }
}
const changes=all("#switches button");
assert.equal(changes.length,7);
for(const [i,b] of changes.entries()){
  b.click();
  assert.equal(get("#methods [aria-pressed=true]").textContent,"按需复问");
  const active=get("#grid [aria-pressed=true]").dataset;
  const x=data.samples.find(s=>s.part===active.part).models[active.key];
  assert.equal(x.paired.applied_v===null,i<3);
  assert.equal(x.retry.applied_v!==null,i<3);
}
const shortcuts=all("nav button");
shortcuts[1].click();
assert.match(get("#explain").textContent,/数值相同/);
assert.match(get("#outcome").textContent,/未采用限值待确认/);
assert.equal(get("#flow .current b").textContent,"6 V");
assert.equal(get("#flow .current div").textContent,"D · L5");
shortcuts[2].click();
assert.equal(all("#evidence .tag.bad").length,3);
assert.equal(get("#outcome b").textContent,"待确认");
shortcuts[3].click();
assert.match(get("#explain").textContent,/截断/);
assert.match(get("#comparison").textContent,/36 个干扰项/);
shortcuts[0].click();
get("#return").click();
assert.equal(doc.activeElement,get("#grid button[aria-pressed=true]"));
doc.activeElement.dispatchEvent(new dom.window.KeyboardEvent("keydown",{key:"ArrowRight"}));
assert.equal(get("#modelName").textContent,"IBM Granite 4.0 1B");
assert.deepEqual(errors,[]);
dom.window.close();
console.log("OK:",total,"lab views, four examples, source lines and keyboard navigation");

{
  const page=new JSDOM(fs.readFileSync("demo/agents.html","utf8"),
    {runScripts:"dangerously",virtualConsole:consoleForPage});
  const doc=page.window.document;
  const get=selector=>doc.querySelector(selector);
  const all=selector=>Array.from(doc.querySelectorAll(selector));
  const payload=JSON.parse(get("#payload").textContent);
  assert.deepEqual(errors,[]);
  assert.match(get("#delta").textContent,/3 \/ 4\s*→\s*4 \/ 4/);
  assert.match(get("#counts").textContent,/25 次推理.*67 次工具调用/);
  assert.match(get("#broader").textContent,/86 次推理.*正确采用 18 个.*错误采用 0 个/);
  assert.equal(all("#models button").length,4);
  assert.equal(all("#mode button").length,2);
  assert.equal(all("#excerpts div").length,4);
  assert.deepEqual(JSON.parse(get("#scores").textContent),payload.excerpts);
  let calls=0;
  for(const card of all("#models button")){
    card.click();
    for(const tab of all("#mode button")){
      tab.click();
      const row=payload[tab.dataset.round].find(r=>r.key===card.dataset.key);
      assert.equal(get("#name").textContent,payload.labels[row.key]);
      assert.equal(get("#models [aria-pressed=true]"),card);
      assert.equal(get("#mode [aria-pressed=true]"),tab);
      assert.equal(get("#result").dataset.open,String(row.status!=="complete"));
      assert.equal(get("#events").open,false);
      assert.equal(get("#weight").open,false);
      assert.doesNotMatch(get("#detail").textContent,/undefined|NaN|null/);
      if(row.status==="complete"){
        assert.match(get("#result").textContent,/2 项违规、1 项临界.*9 项通过/);
        assert.match(get("#facts").textContent,/6 V · 第 10 行/);
        assert.ok(get("#facts").textContent.includes(row.inference.priority.answer.choice));
        assert.match(get("#facts").textContent,/BUS/);
      }else{
        assert.match(get("#result").textContent,/本轮未完成.*abstained/);
        assert.doesNotMatch(get("#facts").textContent,/BUS/);
      }
      get("#inference summary").click();
      assert.deepEqual(JSON.parse(get("#inference pre").textContent),row.inference);
      get("#weight summary").click();
      assert.equal(JSON.parse(get("#weight pre").textContent).sha256,row.sha256);
      get("#events summary").click();
      const events=all("#calls details");
      assert.equal(events.length,row.events.length);
      events.forEach((entry,i)=>{
        entry.querySelector("summary").click();
        assert.ok(entry.open);
        assert.doesNotMatch(entry.querySelector("summary").textContent,/undefined/);
        assert.deepEqual(JSON.parse(entry.querySelector("pre").textContent),row.events[i]);
        calls++;
      });
    }
  }
  assert.equal(calls,67);
  assert.deepEqual(errors,[]);
  page.window.close();
  console.log("OK: 8 agent sessions, 67 tool calls, saved answers and conditional retries");
}
