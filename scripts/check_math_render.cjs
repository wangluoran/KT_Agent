const fs=require('node:fs');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const katex=require('../public/vendor/katex/katex.js');
const context={window:{katex},katex};
vm.createContext(context);
vm.runInContext(fs.readFileSync('public/math-render.js','utf8'),context);
context.KTMath=context.window.KTMath;
const html=fs.readFileSync('public/v2.html','utf8');
const markdown=html.slice(html.indexOf('function mdInline('),html.indexOf('\nlet TOKEN ='));
context.esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
vm.runInContext(markdown,context);
for(const input of [String.raw`$F=ma$`,String.raw`\(\frac{n_1}{n_2}\)`,String.raw`\[ E_k=\frac{1}{2}mv^2 \]`,String.raw`$$\sqrt{x_1^2+x_2^2}$$`]){
 const output=context.mdToHtml(input);
 assert(output.includes('class="katex'),input);
 assert(!output.includes('\uE000'));
}
assert(context.mdToHtml(String.raw`\[x^2\]`).includes('katex-display'));
assert(!context.mdToHtml('`$x$`').includes('class="katex'));
assert(!context.mdToHtml('```latex\n$x$\n```').includes('class="katex'));
assert(!context.mdToHtml('<img src=x onerror=alert(1)>').includes('<img'));
assert(context.mdToHtml('$\\frac{$').includes('katex-error'));
assert(context.mdToHtml('**结论** $F=ma$').includes('<strong>结论</strong>'));
console.log('Formula delimiters, Markdown, code blocks and HTML escaping verified.');
