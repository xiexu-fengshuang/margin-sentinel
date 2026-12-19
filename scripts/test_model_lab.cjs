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
assert.match(get("#outcome").textContent,/5 V ÷ 6 V = 83.3%临界/);
assert.match(get("#explain").textContent,/工作条件/);
const cells=all("#grid button");
assert.equal(cells.length,40);
assert.equal(all("#methods button").length,4);
let total=0;
for(const [mode,tab] of all("#methods button").entries()){
  tab.click();
  for(const cell of cells){
    cell.click();
    const {part,key}=cell.dataset;
    const sample=data.samples.find(s=>s.part===part);
    const {original:o,paired:p}=sample.models[key];
    const value=[o.direct,o.selected_v,o.focus_v,p.applied_v][mode];
    assert.equal(cell.textContent,value===null?(mode===3?"待确认":"未选"):value+" V");
    assert.equal(get("#grid button[aria-pressed=true]"),cell);
    assert.equal(get("#modelName").textContent,data.models[key].label);
    assert.equal(get("#name").textContent,sample.name);
    assert.equal(get("#flow .current b").textContent,cell.textContent);
    assert.equal(get("#outcome b").textContent,(mode===2?o:p).check.severity_label);
    assert.equal(all("#source code").length,sample.lines.length);
    assert.ok(get("#hashes").textContent.includes(data.models[key].sha));
    assert.ok(get("#hashes").textContent.includes(sample.hash));
    assert.doesNotMatch(get("#detail").textContent,/undefined|NaN|null/);
    for(const vote of p.votes){
      const line=all("#evidence .line").find(e=>e.firstChild.textContent==="L"+vote.line);
      assert.equal(line.querySelector("code").textContent,sample.lines[vote.line-1].trim().replace(/\s+/g," "));
      assert.ok(line.querySelector(".tag").textContent.startsWith(vote.pair));
    }
    total++;
  }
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
