const fs=require('fs'),vm=require('vm'),assert=require('assert');
const html=fs.readFileSync('Kati_tryout/outputs/three_iteration_report/dashboard.html','utf8');
const code=html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const elements={},calls=[];
const context={document:{getElementById(id){return elements[id]??={value:id==='comparison'?'all':'',innerHTML:'',querySelectorAll(){return []}}}},Plotly:{react(id,traces){for(const t of traces){assert(t.name);if(t.y)assert.equal(t.x.length,t.y.length)}calls.push({id,count:traces.length})}}};
vm.createContext(context);vm.runInContext(code,context);
assert.equal(calls.length,10);
for(const choice of ['1','2','3','chain','all']){
 elements.comparison.value=choice;calls.length=0;vm.runInContext('draw()',context);
 assert.equal(calls.length,8);assert(calls.every(c=>c.count===(choice==='all'?6:4)));
}
vm.runInContext('visible.clear();draw()',context);assert(elements.message.textContent);
elements.reset.onclick();assert.equal(elements.comparison.value,'all');
const data=JSON.parse(fs.readFileSync('Kati_tryout/outputs/three_iteration_report/dashboard_data.json'));
assert.equal(data.series.length,6);for(const s of data.series)assert.equal(s.points.length,72);
console.log('PASS: six strategies, 72 months, ten plots, comparison selectors, empty state, reset.');
