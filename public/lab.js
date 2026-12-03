const $ = s => document.querySelector(s);
let selected = '';
let experiments=[];
function storageKey(){let account='';try{account=JSON.parse(localStorage.getItem('kt-me')||'{}').username||'';}catch{}return 'kt-lab-notes:'+account+':'+selected;}
function openExperiment(sim){
  if(!sim.url.startsWith('/phet/')&&!sim.url.startsWith('/physics-lab/')) return;
  selected=sim.id;
  $('#title').textContent=sim.title;
  $('#task').textContent=sim.task||'先预测结果，改变一个实验条件，观察变化并记录结论。';
  $('#credit').textContent=sim.credit;
  const bust=sim.url.startsWith('/physics-lab/')?((sim.url.includes('?')?'&':'?')+'v='+Date.now()):'';
  $('#experiment').src=sim.url+bust;
  $('#experiment').title=sim.title;
  $('#open').href=sim.url+bust;
  $('#license').hidden=!sim.license_url;
  if(sim.license_url) $('#license').href=sim.license_url;
  try{$('#notes').value=localStorage.getItem(storageKey())||'';}catch{$('#notes').value='';}
  $('#workspace').hidden=false;
  $('#workspace').scrollIntoView({behavior:'smooth',block:'start'});
}
$('#notes').addEventListener('input',()=>{try{localStorage.setItem(storageKey(),$('#notes').value);}catch{}});
$('#close').onclick=()=>{$('#workspace').hidden=true;$('#experiment').removeAttribute('src');};
async function load(){
  try{
    const token=localStorage.getItem('kt-token')||localStorage.getItem('token')||'';
    const response=await fetch('/api/experiments',{headers:{'X-Token':token}});
    if(response.status===401){$('#catalog').textContent='请先在学习空间登录，再打开物理实验台。';return;}
    if(!response.ok) throw new Error('实验目录暂时不可用');
    const data=await response.json();
    experiments=data.experiments||[];
    $('#summary').textContent=`本地可交互实验 ${experiments.length} 项`;
    render();
  }catch(error){$('#catalog').textContent=error.message;}
}
function matches(sim){const query=$('#search').value.trim();return (!$('#category').value||sim.category===$('#category').value)&&(!query||[sim.title,...(sim.topics||[])].join(' ').includes(query));}
function render(){
    $('#catalog').replaceChildren();
    for(const sim of experiments.filter(matches)){
      const card=document.createElement('article');card.className='card';
      const symbol=document.createElement('div');symbol.className='symbol';symbol.textContent='⚗';
      const title=document.createElement('h2');title.textContent=sim.title;
      const topics=document.createElement('p');topics.className='topics';topics.textContent=sim.topics.join(' · ');
      const description=document.createElement('p');description.textContent=sim.task||'打开完整交互实验，亲手探索物理规律。';
      const button=document.createElement('button');button.textContent='开始实验 →';button.onclick=()=>openExperiment(sim);
      card.append(symbol,title,topics,description,button);$('#catalog').append(card);
    }
    if(!$('#catalog').children.length) $('#catalog').textContent='没有匹配的可运行实验，可查看下方迁移清单。';
}
$('#search').oninput=render;$('#category').onchange=render;
load();
