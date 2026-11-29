const assert=require('node:assert/strict'), fs=require('fs'), vm=require('vm');
function scenario(stored, blocked=false) {
 const handlers={},windowHandlers={},buttons=['light','night'].map(theme=>({dataset:{setTheme:theme},attrs:{},addEventListener(event,fn){this.click=fn},setAttribute(k,v){this.attrs[k]=v}}));
 const document={documentElement:{dataset:{},style:{}},querySelectorAll:()=>buttons,addEventListener:(event,fn)=>handlers[event]=fn,dispatchEvent(){}};
 let saved=stored;
 vm.runInNewContext(fs.readFileSync('api/static/js/theme.js','utf8'),{document,window:{addEventListener:(event,fn)=>windowHandlers[event]=fn},localStorage:{getItem(){if(blocked)throw Error();return saved},setItem(k,v){if(blocked)throw Error();saved=v}},CustomEvent:class{constructor(name,args){this.name=name;this.args=args}}});
 assert.equal(document.documentElement.dataset.theme, stored==='night'&&!blocked?'night':'light');
 handlers.DOMContentLoaded(); buttons[1].click();
 assert.equal(document.documentElement.dataset.theme,'night');
 assert.equal(buttons[1].attrs['aria-pressed'],'true');
 assert.equal(buttons[0].attrs['aria-pressed'],'false');
 assert.equal(document.documentElement.style.colorScheme,'dark');
 windowHandlers.storage({key:'bnb-theme',newValue:'light'});
 assert.equal(document.documentElement.dataset.theme,'light');
}
scenario(null);scenario('night');scenario('invalid');scenario('night',true);
console.log('Theme: default, saved preference, invalid storage, blocked storage, toggling and cross-tab sync pass.');
