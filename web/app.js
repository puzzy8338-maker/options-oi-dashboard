'use strict';
const $=id=>document.getElementById(id);
let entries=[], selected=null, cat='全部', manifest, seq=0;
let favorites=new Set();
try{favorites=new Set(JSON.parse(localStorage.getItem('oi-v22-favorites')||'[]'))}catch{}
const FUTURES='十二類期貨三大法人';
const hasData=e=>e.n||e.occ_n||e.vix_n||e.futures_trade_n;
const text=(id,val)=>$(id).textContent=val??'—';
function selectList(){
  const q=$('search').value.trim().toUpperCase();
  const aliases={'APPL':'AAPL','BRK-B':'BRKB','BRK.B':'BRKB'};
  let found=entries.filter(e=>(cat==='全部'||(cat==='收藏'?favorites.has(e.key):cat===e.category))&&(!q||[e.name,e.key,...(e.symbols||[])].some(x=>x.toUpperCase().includes(q)||x.toUpperCase().includes(aliases[q]||q))));
  text('matches',found.length+' 組標的');
  $('list').replaceChildren();
  for(const e of found){
    const b=document.createElement('button'); b.className='item'+(selected?.key===e.key?' active':'');
    const name=document.createElement('span');name.textContent=(favorites.has(e.key)?'★ ':'')+e.name;
    const value=document.createElement('small');value.textContent=e.ratio!=='無'?e.ratio:(e.occ_ratio&&e.occ_ratio!=='無'?e.occ_ratio+' OCC':'無資料');
    b.append(name,value);b.onclick=()=>show(e);$('list').append(b);
  }
  if(!found.length){let p=document.createElement('p');p.className='subtle';p.textContent='未列入此批次。新代碼請加入 config.json，或在 GitHub Actions 手動更新。';$('list').append(p)}
}
async function show(e){
  selected=e;const ticket=++seq;selectList();
  text('category',e.category);text('title',e.name);text('description',e.notes);
  const futures=e.category===FUTURES;
  text('ratio',e.ratio);text('days',e.n);text('date',e.last_date||'無有效主序列');
  text('snapshot',futures?(e.trade||'無'):(e.occ_ratio||'—'));
  text('capture',futures?(e.trade_date||'無有效買賣超'):(e.occ_capture?'擷取 '+e.occ_capture:''));
  text('value-label',futures?'最新淨未平倉':e.category==='台股'&&e.key!=='tw_6'?'最新賣方－買方':'最新 P/C');
  text('days-label',futures?'有效淨未平倉日期數':'有效主序列日期數');
  text('snapshot-label',futures?'最新當日買賣超':'OCC 最新快照 P/C');
  const age=e.last_date?Math.floor((Date.parse(manifest.end)-Date.parse(e.last_date))/86400000):null;
  text('source','資料來源：'+e.source+(age>7?'｜主序列最後資料距建置日超過 7 天':'')+(futures?'｜買賣超 '+e.futures_trade_n+' 日；參考價格 '+e.price_n+' 日（最新 '+(e.price_date||'無')+'）':''));
  $('favorite').disabled=false;text('favorite',favorites.has(e.key)?'★ 已收藏':'☆ 收藏');
  $('csv').href='data/'+e.key+'.csv';$('csv').download=e.key+'.csv';$('csv').hidden=false;
  text('chart-status',hasData(e)?'載入圖表…':'無有效 OI 資料；不補 0。');
  try{
    let response=await fetch('data/'+e.key+'.json');if(!response.ok)throw Error('HTTP '+response.status);
    let spec=await response.json();if(ticket!==seq)return;
    await Plotly.react($('chart'),spec.data,spec.layout,{responsive:true,displaylogo:false,scrollZoom:true});
    if(ticket===seq)text('chart-status',hasData(e)?'':'無有效 OI 資料；價格曲線不代表 OI 已取得。');
  }catch(err){if(ticket===seq){if(window.Plotly)Plotly.purge($('chart'));text('chart-status','圖表載入失敗：'+err.message)}}
}
$('favorite').onclick=()=>{if(!selected)return;favorites.has(selected.key)?favorites.delete(selected.key):favorites.add(selected.key);try{localStorage.setItem('oi-v22-favorites',JSON.stringify([...favorites]))}catch{}text('favorite',favorites.has(selected.key)?'★ 已收藏':'☆ 收藏');selectList()};
$('search').oninput=selectList;
document.querySelectorAll('#tabs button').forEach(b=>b.onclick=()=>{
  cat=b.dataset.cat;document.querySelectorAll('#tabs button').forEach(x=>x.classList.toggle('selected',x===b));
  if(cat===FUTURES){
    $('search').value='';
    const first=entries.find(e=>e.category===FUTURES);
    if(first&&selected?.category!==FUTURES){show(first);return}
  }
  selectList();
});
(async()=>{try{
  const res=await fetch('manifest.json',{cache:'no-cache'});if(!res.ok)throw Error('HTTP '+res.status);
  manifest=await res.json();entries=manifest.entries;
  text('stamp',(manifest.version||'V22 Pages')+' · 建置時間 '+new Date(manifest.generated).toLocaleString('zh-TW',{timeZone:'Asia/Taipei'})+'（台灣）');
  text('total',entries.length);text('active',manifest.active);text('occ',entries.filter(e=>e.occ_n>0).length);text('period',manifest.start+' ～ '+manifest.end);
  if(manifest.demo)text('notice','空資料測試模式：未查詢外部來源。');
  else if(manifest.active<entries.length)text('notice','部分來源沒有有效 OI；個別圖表顯示最後資料日期，不代表已更新至今日。');
  if(manifest.report){$('report').href=manifest.report;$('report').download='report.zip';$('report').hidden=false}
  selectList();if(entries.length)show(entries.find(e=>e.key==='tw_6')||entries[0]);
}catch(err){text('notice','無法載入資料：'+err.message+'。請先執行 build.py，再透過 HTTP 伺服器開啟網站。')}})();
