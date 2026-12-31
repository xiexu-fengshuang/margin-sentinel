"use strict";
// Operate the actual reports in an offline browser. No HTML or CSS injection.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");

module.exports = async function capture(browser, directory) {
  const shots = {}, failures = [];
  const context = await browser.newContext({
    deviceScaleFactor: 2, viewport: {width: 1340, height: 2400},
    offline: true, reducedMotion: "reduce"
  });
  const ui = await context.newPage();
  await context.route(/^https?:/, route => { failures.push("remote request"); return route.abort(); });
  ui.on("pageerror", err => failures.push(err.message));
  const first = s => ui.locator(s).first();
  const get = s => first(s).innerText();
  async function open(name, width) {
    await ui.setViewportSize({width, height: 2400});
    await ui.goto(pathToFileURL(path.resolve("demo", name + ".html")).href);
    await ui.evaluate(() => document.fonts.ready);
    return JSON.parse(await first("#payload").textContent());
  }
  async function click(s) {
    await first(s).click();
    await ui.mouse.move(0, 0);
  }
  async function shot(name, start, end = start, buttons = {}) {
    await ui.evaluate(() => scrollTo(0, 0));
    const a = await first(start).boundingBox();
    const b = await ui.locator(end).last().boundingBox();
    assert(a && b, name);
    const x = Math.floor(a.x), y = Math.floor(a.y);
    const width = Math.ceil(a.x + a.width - x), height = Math.ceil(b.y + b.height - y);
    const clip = {x, y, width, height};
    assert(y + height <= 2400 && height > 0, name + JSON.stringify(clip));
    const marks = {};
    for (const [key, selector] of Object.entries(buttons)) {
      const p = await first(selector).boundingBox();
      assert(p && p.x >= x-1 && p.y >= y-1 && p.x+p.width <= x+width+1 &&
        p.y+p.height <= y+height+1, name + " " + selector + JSON.stringify({p, clip}));
      marks[key] = {x: p.x-x, y: p.y-y, w: p.width, h: p.height};
    }
    await ui.screenshot({path: path.join(directory, name + ".png"), clip, animations: "disabled"});
    shots[name] = {width, height, marks};
  }
  try {
    const check = async expected => assert.equal(await get("#evidence .ratio"), expected);
    await open("corners.study", 1220);
    const worst = '.atlas [aria-label^="边界 3 "]';
    await click('[aria-label^="R1 功率裕量 标称阻值"]');
    await check("96.0%");
    await shot("nominal", ".atlas", ".atlas", {worst});
    await click(worst);
    await check("101.1%");
    await shot("corner", ".atlas", ".atlas", {worst});
    await open("thresholds", 1230);
    const row = "#trial-list .trial-row:first-child";
    const at = async (key, value, level, buttons) => {
      assert.equal(await first(row).getAttribute("data-level"), level);
      assert.equal(await get(row + " .usage"), value);
      await shot(key, "#trial", row, {row, ...buttons});
    };
    const fields = {volts: "#trial-0", mode: "#trial-direct"};
    assert.equal(await first(fields.volts).inputValue(), "49");
    await at("start49", "101.1%", "violation", fields);
    await first(fields.volts).fill("48");
    await first(fields.volts).blur();
    await at("try48", "97.0%", "critical", fields);
    await click(fields.mode);
    const limit = {press: ".presets button:nth-child(2)"};
    await at("difference", "97.0%", "critical", limit);
    await click(limit.press);
    const threshold = Number(await first("#trial-magnitude").inputValue());
    assert.equal(threshold, Math.sqrt(.25*9500));
    await at("boundary", "100.0%", "violation", limit);

    const project = await open("marginal.study", 1260);
    const targets = project.schematic.targets;
    const page = project.schematic.pages[targets.gge1.page];
    const source = JSON.parse(fs.readFileSync("demo/walkthrough-evidence.json", "utf8"));
    assert.deepEqual([page.title, targets.gge1.x, targets.gge1.y],
      [source.schematic.page, source.schematic.x, source.schematic.y]);
    assert.equal(project.original.summary.total, 5);
    const encoded=Buffer.from(page.svg,"base64");
    fs.writeFileSync(path.join(directory,"page.svg"),encoded);
    // Rasterise the recorded EDA export at 6 px per drawing unit for the moving camera.
    const print=await ui.evaluate(async svg=>{
      const paper=document.createElement("canvas"), image=new Image();
      paper.width=1191*6;paper.height=Math.round(908.5*6);
      image.src="data:image/svg+xml;base64,"+svg;
      await image.decode();
      const g=paper.getContext("2d",{alpha:false});
      g.fillStyle="#fffcf8";g.fillRect(0,0,paper.width,paper.height);
      g.drawImage(image,0,0,paper.width,paper.height);
      return paper.toDataURL("image/png").split(",")[1];
    },page.svg);
    fs.writeFileSync(path.join(directory,"drawing.png"),Buffer.from(print,"base64"));
    const c1 = {low:'[aria-label^="C1 耐压裕量 降压"]', high:'[aria-label^="C1 耐压裕量 上限"]'};
    const pins = {cap:'[data-ref="C1"]', resistor:'[data-ref="R1"]'};
    const link = async (key, ratio, name) => {
      await check(ratio);
      await first(".pin.active").waitFor();
      assert.match(await get("#evidence h2"), new RegExp(name));
      await shot(key + "Map", "#schematic", "#schematic", ["cap", "swap"].includes(key) ? {cap:pins.cap, full:"#schematic button"} : pins);
      await shot(key + "Info", "#evidence", "#evidence .ratio");
    };
    await click(c1.low);
    await check("72.0%");
    await shot("low", "#matrix", "#matrix tr:nth-child(2)", c1);
    await click(c1.high);
    await shot("high", "#matrix", "#matrix tr:nth-child(2)", c1);
    await link("cap", "104.0%", "C1");
    await shot("from", "#variants", "#variants", {option:'[data-mode="candidate"]'});
    await click('[data-mode="candidate"]');
    await link("swap", "65.0%", "C1");
    await shot("to", "#variants", "#variants", {option:'[data-mode="candidate"]'});
    // Use the report's own zoom function at 25 fps, independent of screenshot latency.
    const position = () => first("#schematic svg").evaluate(svg => zoomPosition(svg));
    const from = await position();
    await click("#schematic button");
    await link("wide", "65.0%", "C1");
    const to = await position();
    for(let i=1;i<=14;i++) {
      await first("#schematic svg").evaluate((svg,p)=>drawZoom(svg,p.from,p.to,p.i/14), {from,to,i});
      if(i<14) await shot("zoom"+i,"#schematic","#schematic",{cap:pins.cap});
    }
    await check("65.0%");
    await click(pins.resistor);
    await link("res", "69.3%", "R1");

    const payload = await open("agent", 858);
    const d = payload.session;
    assert.deepEqual(d, JSON.parse(fs.readFileSync("docs/agent-session.json", "utf8")));
    const events = Object.fromEntries(d.events.map(e => [e.key, e.result]));
    assert.equal(d.inference.priority.answer.choice, "VLOGIC");
    assert.equal(d.priority.used, "BUS");
    assert.equal(d.inference.direct.answer.voltage_max_v, 5.5);
    assert.equal(events.direct.extractions[0].rejected.voltage_max_v, "not_absolute_or_rated");
    assert.equal(events.focused.extractions[0].source_lines.voltage_max_v, 10);
    assert.equal(events.focused.extractions[0].values.voltage_max_v, 6);
    assert.equal(events.rest.candidate.by_severity.pass, 9);
    const stage = k => click('nav [data-key="' + k + '"]');
    await stage("priority");
    const probes = {logic: 'button[data-net="VLOGIC"]', bus: 'button[data-net="BUS"]'};
    for (const key of ["logic", "bus"]) {
      await click(probes[key]);
      assert.equal(await get("#detail .counts b"), key === "logic" ? "0" : "2");
      await shot(key, ".probes", "#detail .counts", probes);
    }
    for (const k of ["original", "candidate"]) {
      await stage(k);
      await shot(k, ".device", ".device");
    }
    await stage("rest");
    await shot("results", "#panel .counts", "#panel .counts");
    await open("agents", 1360);
    await click("[data-key=lfm]");
    await click("[data-round=baseline]");
    assert.match(await get("#result"), /本轮未完成/);
    await click("[data-round=retry]");
    assert.match(await get("#facts"), /6 V · 第 10 行/);
    assert.match(await get("#result"), /2 项违规/);
    await ui.setViewportSize({width:1052,height:2400});
    await ui.goto(pathToFileURL(path.resolve("demo/lab-notes.html")).href);
    await ui.evaluate(()=>document.fonts.ready);
    const notes=JSON.parse(await getTextData());
    async function getTextData(){return first("#record").textContent()}
    assert.deepEqual(notes.record,JSON.parse(fs.readFileSync("docs/closed-loop.json","utf8")));
    assert.deepEqual(notes.banks,JSON.parse(fs.readFileSync("docs/bank-review.json","utf8")));
    const bankTargets={rise:"#rise",base:"#base"};
    assert.equal(await get("#capUse"),"79.37%");
    await shot("bankBase","#bank-card","#bank-card",bankTargets);
    await click("#rise");
    await first("#rise[aria-pressed=true]").waitFor();
    assert.equal(await get("#capUse"),"83.33%");
    assert.match(await get("#changed"),/10 颗中有 5 颗/);
    await shot("bankRise","#bank-card","#bank-card",bankTargets);
    await click("#to-loop");
    const choices={before:"[data-step='4']",after:"[data-step='5']",neighbor:"[data-step='8']"};
    for(const [key,item,minimum] of [["before","runBase","3.009146"],["after","runWin","3.186365"],["neighbor","runNear","3.161943"]]){
      await click(choices[key]);
      await first(choices[key]+"[aria-pressed=true]").waitFor();
      assert.equal(await get("#minimum"),minimum+" V");
      await shot(item,"#trial-card","#trial-card",choices);
    }
    assert.deepEqual(failures, []);
    const data = {
      audit: {calls:notes.record.calls,summary:notes.summary,answer:notes.record.answer,banks:notes.banks.cases},
      shots, threshold, sources: payload.source_rows, attempts: d.priority.choices,
      original: events.original.focus.connected_checks.examples,
      candidate: events.candidate.focus.connected_checks.examples,
      bySeverity: events.rest.by_severity, proposal: events.rest.candidate.by_severity,
      missing: events.focused.unmapped, title: page.title, targets, project: project.project,
      checks: project.original.summary.total
    };
    fs.writeFileSync(path.join(directory, "captures.json"), JSON.stringify(data, null, 2)+"\n");
    console.log("Checked " + Object.keys(shots).length + " report crops, source lines and schematic.");
  } finally {
    await context.close();
  }
};
