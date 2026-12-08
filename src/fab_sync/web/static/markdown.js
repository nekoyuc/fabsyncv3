// Markdown is project data. Raw HTML is always text; local links retain their source scope.
const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const parser = window.markdownit({html:false, linkify:true, breaks:false, highlight(code, language) {
  if (language && window.hljs.getLanguage(language) && code.length < 100000) {
    try { return window.hljs.highlight(code, {language, ignoreIllegals:true}).value; } catch { /* Plain code is still readable. */ }
  }
  return escape(code);
}});

function destination(value, scope) {
  if (value.startsWith(location.origin+'/')) value=value.slice(location.origin.length);
  const methodURL=value.match(/^\/api\/projects\/([a-z0-9-]+)\/methods\/([a-f0-9]{16})$/);
  if(methodURL && scope?.kind!=='skill')return {href:value,context:{kind:'method',slug:methodURL[1],target:methodURL[2]}};
  const knowledgeURL=value.match(/^\/api\/knowledge\?path=([^#]+)(?:#(.*))?$/);
  if(knowledgeURL && scope?.kind!=='skill')return {href:value,doc:{kind:'knowledge',path:decodeURIComponent(knowledgeURL[1]),anchor:knowledgeURL[2]||''}};
  const documentURL=value.match(/^\/api\/projects\/([a-z0-9-]+)\/file\?document=([a-f0-9]{16})&version=([1-9][0-9]*)$/);
  if(documentURL && scope?.kind!=='skill')return {href:value,context:{kind:'document',slug:documentURL[1],target:documentURL[2]+'@'+documentURL[3]}};
  const documentPage=value.match(/^\/\?project=([a-z0-9-]+)#document\/([a-f0-9]{16}@[1-9][0-9]*)$/);
  if(documentPage && scope?.kind!=='skill')return {href:value,context:{kind:'document',slug:documentPage[1],target:documentPage[2]}};
  const currentModel=/^\/api\/projects\/[a-z0-9-]+\/blender-models\/[a-z0-9_-]+\/[a-z0-9-]+$/;
  if (currentModel.test(value) && scope?.kind==='project')return {href:value, download:true};
  if (/^https?:\/\//i.test(value)) return {href:value, external:true};
  const artifactURL=value.match(/^\/api\/projects\/([^/]+)\/file\?path=([^#]+)(?:#(.*))?$/);
  if(artifactURL && scope?.kind!=='skill') {
    const slug=decodeURIComponent(artifactURL[1]), path=decodeURIComponent(artifactURL[2]);
    if(!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug) || path.startsWith('/') || path.includes('\\') || path.split('/').some(p=>p.startsWith('.'))) return null;
    return {href:value,doc:{kind:'project',slug,path,anchor:artifactURL[3] || ''}};
  }
  const record = value.match(/^#(requirement|decision|method|external)\/([^/]+)$/);
  if (record && scope?.kind==='project') return {href:value, context:{kind:record[1],target:decodeURIComponent(record[2]),slug:scope.slug}};
  if (value.startsWith('#')) return {anchor:decodeURIComponent(value.slice(1))};
  if (!scope || scope.kind==='skill' || /^[a-z][a-z\d+.-]*:|^\/\/|\\/i.test(value)) return null;
  const [pathname, fragment=''] = value.split('#');
  let decoded;
  try { decoded = decodeURIComponent(pathname); } catch { return null; }
  // Artifact links in reports frequently use a project-root-relative artifacts/ path.
  const base = decoded.startsWith('/') || (scope.kind==='project' && decoded.startsWith('artifacts/'))
    ? [] : (scope.path || '').split('/').slice(0,-1);
  const parts = [...base];
  for (const part of decoded.replace(/^\//,'').split('/')) {
    if (part==='..') { if (!parts.length) return null; parts.pop(); }
    else if (part && part!=='.') { if (part.startsWith('.')) return null; parts.push(part); }
  }
  if (!parts.length) return null;
  const path = parts.join('/');
  const href = scope.kind==='project' ? `/api/projects/${encodeURIComponent(scope.slug)}/file?path=${encodeURIComponent(path)}` : `/api/knowledge?path=${encodeURIComponent(path)}`;
  return {href, doc:{...scope,path,anchor:fragment}};
}
parser.renderer.rules.link_open = (tokens, i, options, env) => {
  let dest;
  try { dest = destination(tokens[i].attrGet('href') || '', env.scope); } catch { dest = null; }
  if (!dest) return '<span class="unavailable-link">';
  tokens[i].meta = dest;
  if (dest.download) return '<a href="'+escape(dest.href)+'">';
  if (dest.anchor!==undefined) return `<a href="#${escape(dest.anchor)}" data-document-anchor="${escape(dest.anchor)}">`;
  if (dest.context) return `<a href="${escape(dest.href)}" data-context-ref="${escape(JSON.stringify(dest.context))}">`;
  return `<a href="${escape(dest.href)}" ${dest.external?'target="_blank" rel="noopener noreferrer"':`data-document-link="${escape(JSON.stringify(dest.doc))}"`}>`;
};
// The closing token's opening mate is immediately discoverable from its nesting level.
parser.renderer.rules.link_close = (tokens, i) => {
  for (let j=i-1;j>=0;j--) if (tokens[j].type==='link_open' && tokens[j].level===tokens[i].level) return tokens[j].meta?'</a>':'</span>';
  return '</span>';
};
parser.renderer.rules.image = (tokens, i, options, env) => {
  const token=tokens[i], alt=token.content;
  let dest;
  try { dest=destination(token.attrGet('src') || '',env.scope); } catch { dest=null; }
  if (dest?.doc?.kind==='project' && /\.(png|jpe?g|webp|svg)$/i.test(dest.doc.path)) return `<img loading="lazy" src="${escape(dest.href)}" alt="${escape(alt)}">`;
  if (dest?.external) return `<a href="${escape(dest.href)}" target="_blank" rel="noopener noreferrer">${escape(alt || 'Open reference image')}</a>`;
  return `<span class="muted">${escape(alt || 'Image unavailable')}</span>`;
};
const heading = parser.renderer.rules.heading_open || ((tokens,i,options,env,self)=>self.renderToken(tokens,i,options));
// Resolve only exact IDs that exist in this project. Never guess acronym meanings.
parser.core.ruler.after('inline','record_references',state=>{
  const records=state.env.scope?.records || [];
  if(!records.length) return;
  const known=new Map(records.map(r=>[r.target,r]));
  const pattern=new RegExp(`(?<![\\w-])(${records.map(r=>r.target.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('|')})(?![\\w-])`,'g');
  for(const block of state.tokens) {
    if(block.type!=='inline') continue;
    const children=[]; let linked=0;
    for(const token of block.children) {
      if(token.type==='link_open') linked++;
      if(!linked && ['text','code_inline'].includes(token.type)) {
        let offset=0;
        for(const match of token.content.matchAll(pattern)) {
          if(match.index>offset) { const t=new state.Token(token.type,'',0); t.content=token.content.slice(offset,match.index); children.push(t); }
          const t=new state.Token('context_record','',0); t.meta=known.get(match[0]); children.push(t); offset=match.index+match[0].length;
        }
        if(offset) { if(offset<token.content.length) { const t=new state.Token(token.type,'',0); t.content=token.content.slice(offset); children.push(t); } }
        else children.push(token);
      } else children.push(token);
      if(token.type==='link_close') linked--;
    }
    block.children=children;
  }
});
parser.renderer.rules.context_record=(tokens,i)=>{
  const ref=tokens[i].meta;
  return `<a class="context-link" href="#${escape(ref.kind)}/${escape(ref.target)}" data-context-ref="${escape(JSON.stringify(ref))}" title="${escape(ref.label)}">${escape(ref.label.length>85?ref.label.slice(0,82)+'…':ref.label)}</a>`;
};
parser.renderer.rules.heading_open = (tokens,i,options,env,self) => {
  const text=tokens[i+1]?.content || '';
  tokens[i].attrSet('data-heading',text.toLowerCase().replace(/[^\p{L}\p{N}\s-]/gu,'').trim().replace(/\s+/g,'-'));
  return heading(tokens,i,options,env,self);
};
export function renderMarkdown(value, scope) {
  const source=String(value ?? ''), frontmatter=source.match(/^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)/);
  const metadata=frontmatter && /^\w[\w-]*:/m.test(frontmatter[1]);
  return `<div class="markdown">${metadata?`<details class="document-metadata"><summary>Document metadata</summary><pre>${escape(frontmatter[1])}</pre></details>`:''}${parser.render(metadata?source.slice(frontmatter[0].length):source,{scope})}</div>`;
}
