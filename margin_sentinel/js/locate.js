// Only changes the supplied editor's view and selection. Never saves a document.
const target = __CLI__.args;
await eda.dmt_Project.waitForReady();
let project;
for (let i = 0; i < 30; i++) {
  project = await eda.dmt_Project.getCurrentProjectInfo();
  if (project?.data?.some(b => b.schematic?.page?.length)) break;
  await new Promise(done => setTimeout(done, 400));
}
if (!project || project.name !== target.project) throw new Error("project mismatch; rescan");
const pages = project.data.filter(b => b.schematic?.uuid === target.sheet)
  .flatMap(b => b.schematic.page || []);
if (!pages.some(p => p.uuid === target.page)) throw new Error("page mismatch; rescan");
const tab = await eda.dmt_EditorControl.openDocument(target.page);
if (!tab) throw new Error("could not open schematic page");
await eda.dmt_EditorControl.waitForDocumentReady(tab);
if (!await eda.dmt_EditorControl.activateDocument(tab)) throw new Error("page activation failed");
await eda.sch_Document.waitForAllDocsConsistent();
const parts = await eda.sch_PrimitiveComponent.getAll("part", false);
const matches = parts.filter(p => p.getState_Designator() === target.ref);
if (matches.length !== 1) throw new Error("missing or ambiguous designator; rescan");
const part = matches[0];
if (part.getState_PrimitiveId() !== target.primitive || part.getState_UniqueId() !== target.uid
    || part.getState_X() !== target.x || part.getState_Y() !== target.y) {
  throw new Error("component changed; rescan");
}
const sel = eda.sch_SelectControl;
await sel.clearSelected();
if (!await sel.doCrossProbeSelect([target.ref], [], [], true, true)) {
  throw new Error("cross-probe failed");
}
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
