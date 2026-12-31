"use strict";
// Run the same checks locally and on the CI runner, with paths independent of the caller's cwd.
const {spawnSync}=require("node:child_process");
const path=require("node:path");
const root=path.resolve(__dirname,"..");
const installed=path.join(root,"demo","out","test-ui","node_modules");
const env={...process.env,NODE_PATH:[installed,process.env.NODE_PATH].filter(Boolean).join(path.delimiter)};
for(const name of ["eda_ready","study_ui","model_lab","workbench_ui","options","divider_lab","lab_notes"]){
  const file="scripts/test_"+name+".cjs";
  console.log("\n"+file);
  const result=spawnSync(process.execPath,[file],{cwd:root,env,stdio:"inherit"});
  if(result.error)throw result.error;
  if(result.status!==0)process.exit(result.status??1);
}
