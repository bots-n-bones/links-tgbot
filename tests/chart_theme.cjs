const assert=require('node:assert/strict'), fs=require('fs'), vm=require('vm');
const handlers={},configs=[],destroyed=[];
let theme='night';
const canvas={dataset:{chartId:'chart'},getContext:()=>({})};
const spec={chart:{type:'radar',data:{labels:['A'],datasets:[{label:'Voice',data:[10],borderColor:'#ff0000',backgroundColor:'#ff0000'}]},options:{scales:{r:{min:0,max:100}}}}};
const document={documentElement:{},getElementById:()=>({textContent:JSON.stringify(spec)}),querySelectorAll:()=>[canvas],addEventListener:(name,fn)=>handlers[name]=fn};
class Chart {static defaults={font:{}};constructor(ctx,config){configs.push(config)} destroy(){destroyed.push(1)}}
vm.runInNewContext(fs.readFileSync('api/static/js/voice-dna-charts.js','utf8'),{document,Chart,requestAnimationFrame:fn=>fn(),getComputedStyle:()=>({getPropertyValue:name=>({'--moss':theme==='night'?'#f4d941':'#2563eb','--muted':theme==='night'?'#8f8c91':'#71717a','--hairline':theme==='night'?'#2f2e2b':'#e4e4e7','--card':theme==='night'?'#1e1e1c':'#ffffff'}[name]||'#111111')})});
assert.equal(configs[0].data.datasets[0].borderColor,'#f4d941');
theme='light';handlers['bnb:theme']();
assert.equal(destroyed.length,1);assert.equal(configs[1].data.datasets[0].borderColor,'#2563eb');
assert.equal(configs[1].options.scales.r.ticks.backdropColor,'#ffffff');assert.equal(configs[1].options.scales.r.grid.color,'#e4e4e7');assert.equal(configs[1].options.scales.r.max,100);
assert.equal(spec.chart.options.scales.r.ticks,undefined);
console.log('Charts follow both guide palettes; scale data and source specs preserved.');
