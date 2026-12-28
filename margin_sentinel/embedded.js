// The local player embeds reports in a sandbox with an opaque origin.
// Only send a constant request to close the viewer, never any report data.
if(window.parent!==window&&window.name==="margin-sentinel-review"){
  window.addEventListener("keydown",event=>{
    if(event.key!=="Escape"||event.isComposing||event.defaultPrevented)return;
    if(event.target.closest?.("input,select,textarea,[contenteditable]"))return;
    window.parent.postMessage("margin-sentinel:close","*");
  });
}
