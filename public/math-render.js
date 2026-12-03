/* Local formula rendering; generated HTML is escaped by the caller first. */
(() => {
  const delimiters=[{left:'$$',right:'$$',display:true},{left:'\\[',right:'\\]',display:true},
    {left:'\\(',right:'\\)',display:false},{left:'$',right:'$',display:false}];
  window.KTMath={
    protect(source){
      const formulas=[];
      const text=String(source??'').replace(/```[\s\S]*?(?:```|$)|`[^`\n]*`|\$\$([\s\S]*?)\$\$|\\\[([\s\S]*?)\\\]|\\\(([\s\S]*?)\\\)|(?<![\\$])\$(?!\$)([^$\n]+?)\$(?!\$)/g,
        (whole,block,square,round,inline)=>{
          if(whole.startsWith('`'))return whole;
          const tex=block??square??round??inline;
          const key='\uE000'+formulas.length+'\uE001';
          formulas.push({tex,display:block!==undefined||square!==undefined});return key;
        });
      return {text,restore(html){return html.replace(/\uE000(\d+)\uE001/g,(key,index)=>{
        const formula=formulas[Number(index)];if(!formula)return key;
        if(!window.katex)return formula.tex.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
        return katex.renderToString(formula.tex,{displayMode:formula.display,throwOnError:false,trust:false,strict:'ignore',maxExpand:1000});
      });}};
    },
    render(element){if(element&&window.renderMathInElement)renderMathInElement(element,{
      delimiters,throwOnError:false,trust:false,strict:'ignore',ignoredTags:['script','style','textarea','pre','code'],maxExpand:1000});}
  };
})();
