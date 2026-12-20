const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1024,height:1024}});
for (const [f,o] of [['icon.svg','AppIcon.png'],['icon-small.svg','AppIcon-small.png']]){
const svg=require('fs').readFileSync(f,'utf8');
await p.setContent(`<html><body style="margin:0;background:transparent">${svg}</body></html>`);
await p.screenshot({path:o,omitBackground:true,clip:{x:0,y:0,width:1024,height:1024}});}
const sizes=[512,128,64,32,16];
await p.setViewportSize({width:1500,height:700});
const big='data:image/png;base64,'+require('fs').readFileSync('AppIcon.png').toString('base64');const sm='data:image/png;base64,'+require('fs').readFileSync('AppIcon-small.png').toString('base64');
const row=(bg)=>`<div style="background:${bg};padding:30px;display:flex;gap:40px;align-items:center">${sizes.map(s=>`<img src="${s<=32?sm:big}" width="${s}" height="${s}">`).join('')}</div>`;
await p.setContent(`<body style="margin:0;font-family:-apple-system">${row('#f2f2f2')}${row('#1e1e1e')}</body>`);
await p.screenshot({path:'preview.png',fullPage:true});await b.close();})();
