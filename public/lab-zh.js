// Translate legacy DOM controls while preserving upstream physics and graphics.
(() => {
  const words = {'Show Help':'显示帮助','Hide Help':'隐藏帮助','sound':'声音','Sound':'声音',
    'friction':'阻尼','Friction':'阻尼','soft':'软','hard':'硬','none':'无','lots':'大',
    'Earth':'地球','Moon':'月球','Jupiter':'木星','Planet X':'未知星球',
    'gravity':'重力','Gravity':'重力','spring softness':'弹簧软硬',
    'Timer':'秒表','timer':'秒表','Start':'开始','Stop':'停止','Reset':'重置',
    'start':'开始','stop':'停止','reset':'重置','Pause':'暂停','Resume':'继续',
    'Periodic Table':'元素周期表','Symbol':'原子符号','Mass Number':'质量数','Net Charge':'净电荷',
    'OK':'确定','Protons':'质子','Neutrons':'中子','Electrons':'电子',
    'Return Skater':'返回滑板者','Reset All':'全部重置','Slow Motion':'慢动作','Normal':'正常速度',
    'click to expand contents':'点击展开','click to collapse contents':'点击收起'};
  function translate(){
    const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
    const patches=[];
    while(walker.nextNode()){
      const n=walker.currentNode;
      if(['SCRIPT','STYLE','TEXTAREA'].includes(n.parentElement?.tagName)) continue;
      const word=n.textContent.trim();
      if(words[word]) patches.push([n,n.textContent.replace(word,words[word])]);
    }
    for(const [n,value] of patches) n.textContent=value;
  }
  let scheduled=false;
  new MutationObserver(()=>{if(scheduled)return;scheduled=true;requestAnimationFrame(()=>{scheduled=false;translate();});})
    .observe(document.body,{subtree:true,childList:true,characterData:true});
  translate();
})();
