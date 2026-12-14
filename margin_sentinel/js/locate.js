// Only changes the supplied editor's view and selection. Never saves a document.
const target = __CLI__.args;
// Opening a large local copy may take tens of seconds after "open" succeeds.
// Bound wall-clock time explicitly: waitForReady may also return immediately.
const deadline = Date.now() + 90000;
let project;
while (Date.now() < deadline) {
  const budget = Math.max(1, Math.min(5000, deadline - Date.now()));
  if (await eda.dmt_Project.waitForReady(undefined, budget)) {
    const current = await eda.dmt_Project.getCurrentProjectInfo();
    if (current?.name && current.name !== target.project) throw new Error("project mismatch; rescan");
    if (current?.name && current.data?.some(b => b.schematic?.page?.length)) {
      project = current;
      break;
    }
  }
  await new Promise(done => setTimeout(done, 400));
}
if (!project) throw new Error("schematic project not ready after 90 s; wait for it to load and retry");
const pages = project.data.filter(b => b.schematic?.uuid === target.sheet)
  .flatMap(b => b.schematic.page || []);
if (!pages.some(p => p.uuid === target.page)) throw new Error("page mismatch; rescan");
const tab = await eda.dmt_EditorControl.openDocument(target.page);
if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab)) {
  throw new Error("could not open schematic page");
}
if (!await eda.dmt_EditorControl.activateDocument(tab)) throw new Error("page activation failed");
if (!(await eda.sch_Document.waitForAllDocsConsistent())?.ok ||
    (await eda.dmt_Schematic.getCurrentSchematicPageInfo())?.uuid !== target.page) {
  throw new Error("schematic page not ready");
}
const parts = await eda.sch_PrimitiveComponent.getAll("part", false);
const matches = parts.filter(p => p.getState_Designator() === target.ref &&
  (!target.unit || p.getState_SubPartName() === target.unit));
if (matches.length !== 1) throw new Error("missing or ambiguous designator; rescan");
const part = matches[0];
if (part.getState_PrimitiveId() !== target.primitive || part.getState_UniqueId() !== target.uid
    || part.getState_X() !== target.x || part.getState_Y() !== target.y) {
  throw new Error("component changed; rescan");
}
const sel = eda.sch_SelectControl;
await sel.clearSelected();
// The designator alone can select every unit. Use the exact primitive ID.
if (!await sel.doSelectPrimitives([target.primitive])) throw new Error("selection failed");
let verified = false;
for (let i = 0; i < 20; i++) {
  const ids = await sel.getAllSelectedPrimitives_PrimitiveId();
  if (ids.length === 1 && ids[0] === target.primitive) { verified = true; break; }
  await new Promise(done => setTimeout(done, 100));
}
if (!verified) throw new Error("selection not verified");
const view = await eda.dmt_EditorControl.zoomToSelectedPrimitives(tab);
if (!view || !(view.left <= target.x && target.x <= view.right &&
              view.bottom <= target.y && target.y <= view.top)) {
  throw new Error("target outside returned viewport");
}
return {selected: target.primitive, viewport: view};
