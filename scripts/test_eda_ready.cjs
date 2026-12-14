// Exercise the shipped editor scripts without EDA, sockets, files or real delays.
const fs = require("node:fs");
const assert = require("node:assert/strict");
const AsyncFunction = (async function(){}).constructor;
const source = file => new AsyncFunction("eda","__CLI__","Date","setTimeout",
  fs.readFileSync("margin_sentinel/js/"+file+".js","utf8"));
const locate=source("locate"), exportBoard=source("export");
const target={project:"/test",sheet:"sch",page:"p",ref:"U1",primitive:"comp",uid:"u",x:4,y:5};

function fixture(readyMs,project="/test"){
  let now=0,opened=0;
  const api={
    dmt_Project:{
      waitForReady:async(uuid,timeout)=>{
        assert.equal(uuid,undefined);assert.ok(timeout>0&&timeout<=5000);
        return now>=readyMs;
      },
      getCurrentProjectInfo:async()=>({name:project,data:[{
        name:"board",schematic:{uuid:"sch",page:[{name:"P1",uuid:"p"}]}
      }]})
    },
    dmt_EditorControl:{
      openDocument:async id=>{assert.equal(id,"p");opened++;return "tab"},
      waitForDocumentReady:async()=>true,activateDocument:async()=>true,
      zoomToSelectedPrimitives:async()=>({left:0,right:10,top:10,bottom:0}),
    },
    dmt_Schematic:{getCurrentSchematicPageInfo:async()=>({uuid:"p"})},
    sch_Document:{waitForAllDocsConsistent:async()=>({ok:true})},
    sch_PrimitiveComponent:{getAll:async()=>[{
      getState_Designator:()=>target.ref,getState_PrimitiveId:()=>target.primitive,getState_UniqueId:()=>target.uid,
      getState_X:()=>target.x,getState_Y:()=>target.y
    }]},
    sch_SelectControl:{
      clearSelected:async()=>{},doSelectPrimitives:async ids=>ids[0]===target.primitive,
      getAllSelectedPrimitives_PrimitiveId:async()=>[target.primitive]
    },
    sch_ManufactureData:{getNetlistFile:async()=>({size:1}),getBomFile:async()=>({size:2})},
    sys_FileSystem:{saveFileToFileSystem:async()=>true}
  };
  return {
    run:fn=>fn(api,{args:fn===locate?target:{outDir:"export"}},{now:()=>now},(done,ms)=>{now+=ms;done()}),
    time:()=>now,opened:()=>opened,
  };
}
(async()=>{
  for(const script of [locate,exportBoard]){
    const slow=fixture(27221);
    const result=await slow.run(script);
    assert.equal(slow.opened(),1);
    assert.ok(slow.time()>=27221&&slow.time()<28000);
    if(script===locate)assert.equal(result.selected,target.primitive);
    else assert.equal(result.boards[0].netlist.saved,true);
    const stuck=fixture(Infinity);
    await assert.rejects(stuck.run(script),/90 s/);
    assert.equal(stuck.opened(),0);
    assert.ok(stuck.time()>=90000&&stuck.time()<90500);
  }
  const other=fixture(0,"/different");
  await assert.rejects(other.run(locate),/project mismatch/);
  assert.equal(other.time(),0);
  assert.equal(other.opened(),0);
  console.log("OK: 27 s delayed project, bounded timeout and wrong project refused before selection");
})().catch(error=>{console.error(error);process.exitCode=1});
