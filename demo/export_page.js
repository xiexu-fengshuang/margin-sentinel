// The bundled example has one board and one schematic page.
await eda.dmt_Project.waitForReady();
let project;
for (let i = 0; i < 40; i++) {
  project = await eda.dmt_Project.getCurrentProjectInfo();
  if (project?.data?.some(b => b.schematic?.page?.length)) break;
  await new Promise(done => setTimeout(done, 500));
}
if (!project?.data) throw new Error("Schematic not ready");
const page = project.data.find(b => b.schematic?.page?.length).schematic.page[0];
const tab = await eda.dmt_EditorControl.openDocument(page.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
await eda.sch_Document.waitForAllDocsConsistent();
const image = await eda.sch_ManufactureData.getPngFile("review", {width: 2400});
if (!image || !image.name.endsWith(".png")) throw new Error("Expected a single PNG page");
const saved = await eda.sys_FileSystem.saveFileToFileSystem(__CLI__.args.file, image, undefined);
return {saved: !!saved, page: page.name, bytes: image.size};
