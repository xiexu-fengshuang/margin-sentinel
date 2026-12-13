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
const filenames = new Set();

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

      // A board and page name may normalize to the same ASCII stem.
      const stem = safeName(board.name) + "__" + safeName(page.name);
      let base = stem;
      for (let n = 2; filenames.has(base.toLowerCase()); n++) base = stem + "__" + n;
      filenames.add(base.toLowerCase());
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
      if (args.schematic) {
        // Graphics are optional. A failed preview must not discard valid exports.
        try {
          entry.sheet = schematic.uuid;
          if (!await eda.dmt_EditorControl.activateDocument(tabId)) throw new Error("cannot activate page");
          const parts = await eda.sch_PrimitiveComponent.getAll("part", false);
          entry.parts = parts.map(c => ({
            uid: c.getState_UniqueId(), primitive: c.getState_PrimitiveId(),
            ref: c.getState_Designator(), x: c.getState_X(), y: c.getState_Y()
          }));
          const svg = await eda.sch_ManufactureData.getSvgFile(base);
          if (!svg || !svg.name.toLowerCase().endsWith(".svg")) {
            throw new Error("no single-page SVG (multi-page ZIP unsupported)");
          }
          const file = outDir + "/" + base + ".svg";
          if (!await eda.sys_FileSystem.saveFileToFileSystem(file, svg, undefined)) {
            throw new Error("could not save SVG");
          }
          entry.svg = file;
        } catch (err) {
          entry.previewError = String(err.message || err);
        }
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
