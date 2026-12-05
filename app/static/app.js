const form=document.getElementById("uploadForm"),fileInput=document.getElementById("gameFile");
const fileName=document.getElementById("fileName"),statusBox=document.getElementById("status");
const report=document.getElementById("report"),reportContent=document.getElementById("reportContent"),button=document.getElementById("uploadBtn");
fileInput.addEventListener("change",()=>{fileName.textContent=fileInput.files[0]?.name||"Tap to browse files"});
document.getElementById("refreshBtn").addEventListener("click",loadLibrary);
document.getElementById("closeReport").addEventListener("click",()=>report.classList.add("hidden"));
document.getElementById("library").addEventListener("click",event=>{
 const convertButton=event.target.closest("[data-convert-game]");
 if(convertButton)convertGame(convertButton.dataset.convertGame,convertButton);
});
form.addEventListener("submit",async e=>{
 e.preventDefault();const file=fileInput.files[0];if(!file)return;
 button.disabled=true;statusBox.textContent="Uploading and inspecting game…";report.classList.add("hidden");
 try{
  const data=new FormData();data.append("file",file);
  const response=await fetch("/api/uploads",{method:"POST",body:data});
  const result=await response.json();if(!response.ok)throw new Error(result.detail||"Upload failed");
  renderReport(result);statusBox.textContent="Game archive added to your library.";fileInput.value="";fileName.textContent="Tap to browse files";
  await loadLibrary();
 }catch(err){statusBox.textContent="Error: "+err.message}
 finally{button.disabled=false}
});
async function loadLibrary(){
 const library=document.getElementById("library");library.innerHTML='<div class="empty">Loading games…</div>';
 try{
  const res=await fetch("/api/games");const data=await res.json();if(!res.ok)throw new Error(data.detail||"Could not load library");
  if(!data.games.length){library.innerHTML='<div class="empty">Your library is empty. Upload a Ren’Py ZIP or APK to get started.</div>';return}
  library.innerHTML=data.games.map(g=>{
   const r=g.report;
    const action=g.has_web_build?`<a href="/play/${encodeURIComponent(g.game_id)}">Play game →</a>`:g.can_convert?`<button data-convert-game="${escapeHtml(g.game_id)}">Convert &amp; play</button>`:`<button class="secondary" onclick="showGameReport('${escapeHtml(g.game_id)}')">View report</button>`;
    const readiness=g.has_web_build?'<span style="color:#8ce6c5">Web build available</span>':g.can_convert?'<span>Ready for local conversion</span>':'<span>Not converted</span>';
    return `<article class="game-card"><h3>${escapeHtml(r.title)}</h3><p>Engine: ${escapeHtml(r.engine_version)}<br>Scripts: ${(r.files[".rpy"]||0)+(r.files[".rpyc"]||0)} · Archives: ${r.files[".rpa"]||0}</p><p>${readiness}</p><div class="card-actions">${action}<button class="secondary" onclick="showGameReport('${escapeHtml(g.game_id)}')">Details</button></div></article>`;
  }).join("");
 }catch(err){library.innerHTML=`<div class="empty">Library error: ${escapeHtml(err.message)}</div>`}
}
 async function convertGame(id,convertButton){
  convertButton.disabled=true;statusBox.textContent="Building the browser version with your local Ren’Py SDK. This can take a while.";
  try{
   const response=await fetch("/api/games/"+encodeURIComponent(id)+"/convert",{method:"POST"});
   const result=await response.json();if(!response.ok)throw new Error(result.detail||"Conversion failed");
   if(result.status!=="completed")throw new Error("Ren’Py did not finish the web build.");
   statusBox.textContent="Build ready. Opening game…";
   window.location.assign("/play/"+encodeURIComponent(id));
  }catch(err){statusBox.textContent="Conversion error: "+err.message;convertButton.disabled=false}
 }
async function showGameReport(id){
 try{const res=await fetch("/api/games/"+encodeURIComponent(id));const data=await res.json();if(!res.ok)throw new Error(data.detail||"Unable to read report");
 renderReport({game_id:id,report:data.report});report.scrollIntoView({behavior:"smooth"});
 }catch(err){statusBox.textContent=err.message}
}
function renderReport(result){
 const r=result.report;report.classList.remove("hidden");
 const stats=[["Game",r.title],["Ren'Py version",r.engine_version],["Python generation",r.python_generation],["Browser readiness",r.web_readiness],["Suggested runtime",r.recommended_runtime]];
 reportContent.innerHTML=`<div class="report-grid">${stats.map(([k,v])=>`<div class="stat"><small>${escapeHtml(k)}</small><strong>${escapeHtml(v)}</strong></div>`).join("")}</div>
 <h3>File inventory</h3><div class="report-grid">${Object.entries(r.files).filter(([,v])=>v>0).map(([k,v])=>`<div class="stat"><small>${escapeHtml(k)}</small><strong>${v}</strong></div>`).join("")||"<p>No recognized files counted.</p>"}</div>
 <h3>Warnings and notes</h3><ul>${(r.warnings.length?r.warnings:["No static-analysis warnings. This does not prove runtime compatibility."]).map(x=>`<li class="warning">${escapeHtml(x)}</li>`).join("")}</ul>
 <p class="muted">${r.web_readiness==="Browser-tested local build"?"The bundled browser build was smoke-tested locally and reached gameplay; a full playthrough was not tested.":"Static analysis only. The game has not been launched or fully tested."}</p>`;
}
function escapeHtml(value){return String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
loadLibrary();
