// One JLCEDA netlist, BOM and optional SVG bundle per board. Coordinates
// belong to individual pages, so read them only after verifying the active page.
const args = __CLI__.args || {};
const outDir = String(args.outDir || "").replace(/\\/g, "/").replace(/\/+$/, "");
if (!outDir) throw new Error("outDir is required");

let project, boards;
const deadline = Date.now() + 90000;
while (Date.now() < deadline) {
  const budget = Math.max(1, Math.min(5000, deadline - Date.now()));
  if (await eda.dmt_Project.waitForReady(undefined, budget)) {
    project = await eda.dmt_Project.getCurrentProjectInfo();
    boards = project?.data?.filter(b => b.schematic?.page?.length);
    if (boards?.length) break;
  }
  await new Promise(done => setTimeout(done, 400));
}
if (!boards?.length) throw new Error("no ready schematic pages after 90 s; check the project and retry");
const selected = args.board == null ? boards : boards.filter(b => b.name === args.board);
if (selected.length !== 1) {
  throw new Error("Select one board with --board / board: " + JSON.stringify(boards.map(b => b.name)));
}
const board = selected[0], sheet = board.schematic;
const safeName = text => String(text || "board").replace(/[^A-Za-z0-9_.-]+/g, "_");
const base = safeName(board.name) + "__" + safeName(sheet.page[0].name);

async function activatePage(page) {
  const editor = eda.dmt_EditorControl;
  const tab = await editor.openDocument(page.uuid);
  if (!tab || !await editor.waitForDocumentReady(tab) || !await editor.activateDocument(tab)) {
    throw new Error("could not open page " + page.name);
  }
  const state = await eda.sch_Document.waitForAllDocsConsistent();
  const current = await eda.dmt_Schematic.getCurrentSchematicPageInfo();
  if (!state?.ok || current?.uuid !== page.uuid) {
    throw new Error("page not ready or active page mismatch: " + page.name);
  }
}

async function save(file, suffix) {
  if (!file?.size) return null;
  const path = outDir + "/" + base + suffix;
  const saved = await eda.sys_FileSystem.saveFileToFileSystem(path, file);
  return {file: path, size: file.size, saved: !!saved};
}

await activatePage(sheet.page[0]);
const make = eda.sch_ManufactureData;
const netlist = await save(await make.getNetlistFile(base + "_netlist", "JLCEDA"), "_netlist.enet");
if (!netlist?.saved) throw new Error("could not export schematic netlist");
const bom = await save(await make.getBomFile(base + "_bom", "csv"), "_bom.csv");
const preview = {};
if (args.schematic) {
  try {
    const file = await make.getSvgFile(base);
    const bundle = file?.name?.toLowerCase().endsWith(".zip");
    if (!bundle && (sheet.page.length !== 1 || !file?.name?.toLowerCase().endsWith(".svg"))) {
      throw new Error("unrecognized schematic preview format");
    }
    const result = await save(file, bundle ? ".zip" : ".svg");
    if (!result?.saved) throw new Error("could not save schematic preview");
    preview[bundle ? "bundle" : "svg"] = result.file;
  } catch (err) {
    preview.previewError = String(err.message || err);
  }
}

const pages = [];
for (const [i, page] of sheet.page.entries()) {
  const entry = {
    board: board.name, sheet: sheet.uuid, sheetName: sheet.name, page: page.name,
    pageUuid: page.uuid, pageNumber: i + 1, netlist, bom, skipped: null, ...preview
  };
  if (args.schematic) {
    try {
      if (i) await activatePage(page);
      const parts = await eda.sch_PrimitiveComponent.getAll("part", false);
      entry.parts = parts.map(c => {
        // Some library symbols do not expose a subpart name.
        let unit;
        try { unit = c.getState_SubPartName(); } catch (_) { unit = undefined; }
        return {
          uid: c.getState_UniqueId(), primitive: c.getState_PrimitiveId(),
          ref: c.getState_Designator(), unit, x: c.getState_X(), y: c.getState_Y()
        };
      });
    } catch (err) {
      entry.partsError = String(err.message || err);
    }
  }
  pages.push(entry);
}
return {
  project: {
    uuid: project.uuid, name: project.name, friendlyName: project.friendlyName, boards: [board.name]
  },
  boards: pages
};