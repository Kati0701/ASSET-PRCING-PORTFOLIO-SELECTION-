import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
const ROOT=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const WORK=path.join(ROOT,'outputs/three_iteration_report');
const BUILD=path.join(WORK,'.build');
const moduleRoot=process.env.RUNTIME_NODE_MODULES;
const {FileBlob,PresentationFile}=await import(pathToFileURL(path.join(moduleRoot,'@oai/artifact-tool/dist/artifact_tool.mjs')).href);
const SOURCE=path.join(ROOT,'outputs/economic_analysis_slides/deliverables/Kati_Iterations_4_4.2_4.3_Economic_Analysis_v2.pptx');
const MAP={'4':'1','4.2':'2','4.3':'3'};
function rename(value){
 let text=String(value);
 text=text.replace(/Iteration 2 is excluded/gi,'The historical Gamma-5 trial is excluded');
 text=text.replace(/\b(stage|iteration)(4\.2|4\.3|4)(?![\d.])/gi,(_,w,n)=>`${w} ${n}`);
 text=text.replace(/(?<![\w.])4(?:\.[23])?(?![\d.])/g,n=>MAP[n]);
 return text;
}
await fs.mkdir(path.join(BUILD,'previews'),{recursive:true});
await fs.mkdir(path.join(WORK,'slides'),{recursive:true});
const p=await PresentationFile.importPptx(await FileBlob.load(SOURCE));
const tableColumns={3:2,5:5,7:2,10:2,12:4,15:2,17:4,23:2,29:2,30:3};
const chartOwners=[];const tableOwners=[];const dataBefore=[];const dataAfter=[];
let textEdits=0;
for(const [index,s] of p.slides.items.entries()){
 for(const shape of s.shapes.items){
  if(shape.position.top>=655)continue; // Keep exact source paths and page numbers.
  const old=String(shape.text),updated=rename(old);
  if(old!==updated){shape.text.replace(old,updated);textEdits++;}
 }
 for(const t of s.tables.items){
  tableOwners.push(index+1);
  const cols=tableColumns[index+1];if(!cols)throw new Error('Unknown source table layout');
  for(let row=0;row<t.rows.length;row++)for(let col=0;col<cols;col++){
   const cell=t.getCell(row,col),old=String(cell.text),updated=rename(old);
   if(old!==updated){cell.text.replace(old,updated);textEdits++;}
  }
 }
 for(const c of s.charts.items){
  chartOwners.push(index+1);
  for(const series of c.series.items){
   dataBefore.push([...series.values]);
   series.name=rename(series.name);
   series.categories=series.categories.map(v=>rename(v));
   dataAfter.push([...series.values]);
  }
  if(c.categories?.length)c.categories=c.categories.map(rename);
 }
 const notes=String(s.speakerNotes.text);
 const cut=notes.indexOf('\n\nEvidence / sources');
 s.speakerNotes.text=cut>=0?rename(notes.slice(0,cut))+notes.slice(cut):rename(notes);
}
if(JSON.stringify(dataBefore)!==JSON.stringify(dataAfter))throw new Error('Chart numeric values changed');
await(await PresentationFile.exportPptx(p)).save(path.join(BUILD,'candidate.pptx'));
await fs.writeFile(path.join(BUILD,'edit_manifest.json'),JSON.stringify({source:SOURCE,mapping:MAP,slides:p.slides.items.length,textEdits,tableOwners,chartOwners,chartValuesUnchanged:true},null,2));
for(const [i,s] of p.slides.items.entries()){
 const image=await p.export({slide:s,format:'png',scale:1});
 await fs.writeFile(path.join(BUILD,'previews',`slide-${i+1}.png`),new Uint8Array(await image.arrayBuffer()));
}
console.log(JSON.stringify({slides:p.slides.items.length,textEdits,tableOwners,chartOwners,chartValuesUnchanged:true}));
