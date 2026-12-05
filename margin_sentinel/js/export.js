// Export JLCEDA JSON netlists and BOM CSV for every page of every board.
// Invoked through: lceda-pro invoke --session <id> --code-file export.js --args '{"outDir":"..."}'
const args = __CLI__.args || {};
const outDir = String(args.outDir || "").replace(/\\/g, "/").replace(/\/+$/, "");
if (!outDir) throw new Error("outDir is required");

await eda.dmt_Project.waitForReady();
let project = await eda.dmt_Project.getCurrentProjectInfo();
for (let i = 0; i < 20; i++) {
  if (project && project.data && project.data.some(function (b) { return b.schematic && b.schematic.page && b.schematic.page.length; })) break;
  await new Promise(function (r) { setTimeout(r, 500); });
  await eda.dmt_Project.waitForReady();
  project = await eda.dmt_Project.getCurrentProjectInfo();
}
if (!project) throw new Error("getCurrentProjectInfo returned undefined");
const boards = [];

function safeName(text) {
  return String(text || "board").replace(/[^A-Za-z0-9_.-]+/g, "_");
}

for (const board of project.data || []) {
  const schematic = board.schematic;
  if (!schematic || !schematic.page || schematic.page.length === 0) continue;
  for (const page of schematic.page) {
    const entry = {
      board: board.name,
      page: page.name,
      pageUuid: page.uuid,
      netlist: null,
      bom: null,
      skipped: null
    };
    try {
      const tabId = await eda.dmt_EditorControl.openDocument(page.uuid);
      if (!tabId) {
        entry.skipped = "openDocument returned undefined";
        boards.push(entry);
        continue;
      }
      await eda.dmt_EditorControl.waitForDocumentReady(tabId);
      await eda.sch_Document.waitForAllDocsConsistent();

      const base = safeName(board.name) + "__" + safeName(page.name);
      const netFile = await eda.sch_ManufactureData.getNetlistFile(base + "_netlist", "JLCEDA");
      if (netFile) {
        const netPath = outDir + "/" + base + "_netlist.enet";
        const saved = await eda.sys_FileSystem.saveFileToFileSystem(netPath, netFile, undefined);
        entry.netlist = { file: netPath, size: netFile.size, saved: !!saved };
      }
      const bomFile = await eda.sch_ManufactureData.getBomFile(base + "_bom", "csv");
      if (bomFile) {
        const bomPath = outDir + "/" + base + "_bom.csv";
        const saved = await eda.sys_FileSystem.saveFileToFileSystem(bomPath, bomFile, undefined);
        entry.bom = { file: bomPath, size: bomFile.size, saved: !!saved };
      }
    } catch (err) {
      entry.skipped = String((err && err.message) || err);
    }
    boards.push(entry);
  }
}

return {
  project: {
    uuid: project.uuid,
    name: project.name,
    friendlyName: project.friendlyName,
    boards: (project.data || []).map((b) => b.name)
  },
  boards
};
