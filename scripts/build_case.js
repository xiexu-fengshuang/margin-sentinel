// Build one deterministic test project for the MarginSentinel cases.
// args: {friendly, name, description, libraryUuid, components:[{ref,device,x,y,nets,dangling}]}
const a = __CLI__.args;
const libraryUuid = a.libraryUuid || await eda.lib_LibrariesList.getSystemLibraryUuid();

const projectId = await eda.dmt_Project.createProject(
  a.friendly,
  a.name,
  undefined,
  undefined,
  a.description,
  undefined,
  EDMT_ProjectFileFormat.EPRJ3
);
if (!projectId) throw new Error("createProject returned undefined");
// The workspace syncs new projects asynchronously; openProject right after
// createProject returns false. Wait until the project record is queryable.
let opened = false;
for (let i = 0; i < 10 && !opened; i++) {
  await new Promise(function (r) { setTimeout(r, 500); });
  const brief = await eda.dmt_Project.getProjectInfo(projectId);
  if (brief) opened = await eda.dmt_Project.openProject(projectId);
}
if (!opened) throw new Error("could not open newly created project");
if (!(await eda.dmt_Project.waitForReady())) throw new Error("project tree not ready");

async function readBoard() {
  await eda.dmt_Project.waitForReady();
  const info = await eda.dmt_Project.getCurrentProjectInfo();
  const board = ((info && info.data) || []).filter(function (b) {
    return b.schematic && b.schematic.page && b.schematic.page.length;
  })[0];
  return { info: info, board: board || null };
}

let state = await readBoard();
// createProject does not initialise any documents; the default board template
// is created asynchronously by the workbench, so give it a short chance first.
for (let i = 0; i < 20 && !state.board; i++) {
  await new Promise(function (r) { setTimeout(r, 500); });
  state = await readBoard();
}
if (!state.board) {
  // Explicit creation is the documented deterministic path.
  const created = await eda.dmt_Board.createBoard();
  if (created === undefined) throw new Error("dmt_Board.createBoard() returned undefined");
  for (let i = 0; i < 20 && !state.board; i++) {
    await new Promise(function (r) { setTimeout(r, 500); });
    state = await readBoard();
  }
}
if (!state.board) throw new Error("project has no schematic page after board creation");
let info = state.info;
let board = state.board;
const ctx = {
  projectId: projectId,
  schematicName: board.schematic.name,
  pageName: board.schematic.page[0].name
};

const placed = [];
for (const spec of a.components) {
  const add = await eda.sch_SourcePrimitiveComponent.add({
    projectId: ctx.projectId,
    schematicName: ctx.schematicName,
    pageName: ctx.pageName,
    libraryUuid: libraryUuid,
    name: spec.device,
    x: spec.x,
    y: spec.y,
    designator: spec.ref,
    rotation: 90,
    mirror: false
  });
  if (!add.ok) throw new Error(spec.ref + " place failed: " + JSON.stringify(add.error));
  const primitiveId = add.value.primitiveId;
  const geo = await eda.sch_SourcePin.getGeometry({
    projectId: ctx.projectId,
    schematicName: ctx.schematicName,
    pageName: ctx.pageName,
    primitiveId: primitiveId
  });
  if (!geo.ok) throw new Error(spec.ref + " geometry failed: " + JSON.stringify(geo.error));

  const wires = [];
  for (const pin of geo.value) {
    const number = String(pin.pinNumber);
    const net = (spec.nets || {})[number];
    const dangling = (spec.dangling || []).map(String).indexOf(number) >= 0;
    if (!net && !dangling) continue;
    const dir = pin.y >= spec.y ? 1 : -1;
    const flagY = pin.y + dir * 40;
    if (net) {
      const isGnd = net.toUpperCase() === "GND";
      const flag = await eda.sch_SourcePrimitiveComponent.addNetFlag({
        projectId: ctx.projectId,
        schematicName: ctx.schematicName,
        pageName: ctx.pageName,
        type: isGnd ? "Ground" : "Power",
        net: net,
        x: pin.x,
        y: flagY,
        rotation: 0,
        mirror: false
      });
      if (!flag.ok) throw new Error(spec.ref + " flag " + net + " failed: " + JSON.stringify(flag.error));
    }
    const wire = await eda.sch_SourcePrimitiveWire.add({
      projectId: ctx.projectId,
      schematicName: ctx.schematicName,
      pageName: ctx.pageName,
      line: [pin.x, pin.y, pin.x, flagY]
    });
    if (!wire.ok) throw new Error(spec.ref + " wire failed: " + JSON.stringify(wire.error));
    wires.push({ pin: number, net: net || null, from: [pin.x, pin.y], to: [pin.x, flagY] });
  }
  placed.push({ ref: spec.ref, device: spec.device, primitiveId: primitiveId, pins: geo.value, wires: wires });
}

await eda.sch_Document.save();
let ready = await eda.sch_SourceDocument.waitForPersistReady({ projectId: projectId, timeoutMs: 60000 });
if (!ready.ok && ready.error && ready.error.code === "PERSIST_TIMEOUT") {
  ready = await eda.sch_SourceDocument.waitForPersistReady({ projectId: projectId, timeoutMs: 120000 });
}
await eda.sch_Document.waitForAllDocsConsistent();

return {
  projectId: projectId,
  ctx: ctx,
  persist: ready,
  pages: board.schematic.page.map(function (p) { return { name: p.name, uuid: p.uuid }; }),
  placed: placed,
  projectInfo: {
    friendlyName: info.friendlyName,
    name: info.name,
    boards: (info.data || []).map(function (b) { return b.name; })
  }
};
