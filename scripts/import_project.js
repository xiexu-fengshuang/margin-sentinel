// Import a non-.eprj3 EDA archive (e.g. .epro2) into an offline-client folder project.
// args: {path, folderPath, fileType}
const a = __CLI__.args || {};
if (!a.path) throw new Error("path is required");
if (!a.folderPath) throw new Error("folderPath is required");

const file = await eda.sys_FileSystem.readFileFromFileSystem(a.path);
if (!file) throw new Error("could not read project file: " + a.path);

const imported = await eda.sys_FileManager.importProjectByProjectFile(
  file,
  a.fileType || "EasyEDA Pro",
  { importOption: "ImportDocumentExtractLibraries", associateFootprint: true, associate3DModel: false },
  { operation: "Offline Client Local Path", folderPath: a.folderPath, fileFormat: "eprj3" }
);
return { fileName: file.name, fileSize: file.size, imported: imported || null };
