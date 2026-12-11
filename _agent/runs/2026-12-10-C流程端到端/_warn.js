let asked=0, exported=0;
global.confirm=(m)=>{asked++; return false;};
global.localStorage={getItem:()=>null,setItem:()=>{}};
global.document={getElementById:()=>({textContent:0,value:0}),querySelectorAll:()=>[],createElement:()=>({click(){exported++;}}),querySelector:()=>null};
global.Blob=class{};global.URL={createObjectURL:()=>'b'};

const KEY='b13_judgments_v1';
const ans = (()=>{ try{ return JSON.parse(localStorage.getItem(KEY)||'{}'); }catch(e){ return {}; } })();
function save(){ try{ localStorage.setItem(KEY, JSON.stringify(ans)); }catch(e){} }
function paint(){ const n=Object.keys(ans).length;
  document.getElementById('n').textContent=n; document.getElementById('p').value=n;
  const el=document.getElementById('save');
  if(el) el.textContent = n? '（已自动保存 '+n+' 条）' : '';
}
function restore(){
  for(const k in ans){
    const i=+k, v=ans[k];
    const card=document.getElementById('c'+i); if(!card) continue;
    card.className='c '+(v===1?'done1':v===0?'done0':'doneu');
    const btn=[...card.querySelectorAll('button')].find(b=>(b.getAttribute('onclick')||'').indexOf('pick('+i+','+v+',')===0);
    if(btn) btn.classList.add('on');
  }
  paint();
}
function resetAll(){
  if(!confirm('确定清空全部判定？清空后不可恢复（已导出的 csv 不受影响）。')) return;
  for(const k in ans) delete ans[k];
  save();
  document.querySelectorAll('.c').forEach(c=>{ c.className='c'; c.querySelectorAll('button').forEach(b=>b.classList.remove('on')); });
  paint();
}
function pick(i,v,btn){
  ans[i]=v;
  const card=document.getElementById('c'+i);
  card.className='c '+(v===1?'done1':v===0?'done0':'doneu');
  [...card.querySelectorAll('button')].forEach(b=>b.classList.remove('on'));
  btn.classList.add('on');
  save();
  const n=Object.keys(ans).length;
  paint();
  if(n===60){
    setTimeout(()=>{ if(confirm('60 张都判完了，现在导出结果？')) exportCsv(); },200);
  }
}
function exportCsv(force){
  const un=[...Array(60)].map((_,k)=>k+1).filter(i=>ans[i]===undefined);
  if(un.length && !force){
    if(!confirm('还有 '+un.length+' 张没判（第 '+un.slice(0,8).join('、')+(un.length>8?'…':'')+' 张）。判分器会拒收不完整的 csv——这是故意的，防止中途挑数。仍要导出吗？')) return;
  }
  let out='index,is_fake\n';
  for(let i=1;i<=60;i++) out+=i+','+(ans[i]===undefined?'':ans[i])+'\n';
  const blob=new Blob([out],{type:'text/csv;charset=utf-8'});
  const a=document.createElement('a');
  a.href=URL.createObjectURL(blob); a.download='b13_judgments.csv'; a.click();
}
restore();

ans[1]=1;
exportCsv();
if(asked!==1) throw new Error('未判时没有提示，asked='+asked);
if(exported!==0) throw new Error('被拒绝后仍然导出了');
console.log('PASS 未判时导出会先提示，拒绝后不产生文件');
