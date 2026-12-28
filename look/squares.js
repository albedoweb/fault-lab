(function(){
  'use strict';
  var root=document.querySelector('.sq-block'); if(!root||!root.closest||!window.matchMedia) return;
  var META=JSON.parse(document.getElementById('sq-meta').textContent);
  var D=JSON.parse(document.getElementById('sq-data').textContent);
  var box=root.querySelector('.sq-strip');
  var statusEl=root.querySelector('.sq-status'), clearBtn=root.querySelector('.sq-clear');
  var moreBtn=root.querySelector('.sq-more'), extra=root.querySelector('.sq-extra');
  var chips=[].slice.call(root.querySelectorAll('.sq-chip'));
  var radios=[].slice.call(root.querySelectorAll('input[name="sq-by"]'));
  var reduce=window.matchMedia('(prefers-reduced-motion: reduce)');
  var narrow=window.matchMedia('(max-width: 760px)');
  var idle=statusEl.textContent;
  var RES={}, FAM={}; META.res.forEach(function(r,i){r.pos=i;RES[r.id]=r}); META.fam.forEach(function(f,i){f.pos=i;FAM[f.id]=f});
  var DIMS=['result','system','round'], MODES=['fault','system','result','round'];
  var state={by:'fault',result:{},system:{},round:{}};
  var els=[];
  [].forEach.call(box.querySelectorAll('a.sq'),function(a){
    els[+a.getAttribute('data-i')]=a; a.removeAttribute('title'); a.setAttribute('role','button'); a.tabIndex=-1;
  });
  var current=0; // roving tabindex: one square is in the tab order, the arrow keys move
  function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
  function sysName(s){return META.sys[s]||s}

  /* ---------- grouping: the data is already in its fixed order (type of failure, fault, system) ---------- */
  function plan(by){
    var groups={}, order=[];
    D.forEach(function(c,i){
      var key, name, pos;
      if(by==='system'){ key=c.s; name=sysName(c.s); pos=name.toLowerCase(); }
      else if(by==='result'){ key=c.x; name=c.x==='control'?'Control runs, nothing broken':c.x==='mine'?'My mistakes, not counted':RES[c.x].name; pos=RES[c.x].pos; }
      else if(by==='round'){ key='r'+c.r; name='Round '+c.r; pos=c.r; }
      else { key=c.g; name=FAM[c.g].name; pos=FAM[c.g].pos; }
      var g=groups[key]; if(!g){ g=groups[key]={key:key,name:name,pos:pos,items:[]}; order.push(g); }
      g.items.push(i);
    });
    return order.sort(function(a,b){return a.pos<b.pos?-1:a.pos>b.pos?1:0});
  }
  function regroup(animate){
    hideCard();
    var anim=animate&&!reduce.matches&&!!els[0].animate, first;
    if(anim) first=els.map(function(e){return e.getBoundingClientRect()});
    var frag=document.createDocumentFragment();
    plan(state.by).forEach(function(g){
      var s=document.createElement('section'); s.className='sq-g';
      var id='sq-g-'+String(g.key).replace(/[^a-z0-9]+/gi,'-');
      s.setAttribute('aria-labelledby',id);
      s.innerHTML='<h3 id="'+id+'"><span class="gn">'+esc(g.name)+'</span> <span class="gc"></span></h3><div class="sqs"></div>';
      g.items.forEach(function(i){s.lastChild.appendChild(els[i])});
      frag.appendChild(s);
    });
    box.textContent=''; box.appendChild(frag); box.setAttribute('data-by',state.by);
    box.classList.toggle('anim',anim);
    applyFilter();
    if(anim) els.forEach(function(e,i){
      var l=e.getBoundingClientRect(), dx=first[i].left-l.left, dy=first[i].top-l.top;
      if(dx||dy) e.animate([{transform:'translate('+dx+'px,'+dy+'px)'},{transform:'none'}],{duration:440,delay:i*0.6,easing:'cubic-bezier(.3,.7,.2,1)',fill:'backwards'});
    });
  }

  /* ---------- filters ---------- */
  function has(o){for(var k in o) if(o[k]) return true; return false}
  function shown(c){
    return (!has(state.result)||state.result[c.x])&&(!has(state.system)||state.system[c.s])&&(!has(state.round)||state.round[c.r]);
  }
  function applyFilter(){
    var active=DIMS.some(function(d){return has(state[d])}), n=0;
    D.forEach(function(c,i){var on=shown(c); if(on)n++; els[i].classList.toggle('off',!on)});
    [].forEach.call(box.querySelectorAll('.sq-g'),function(s){
      var all=s.querySelectorAll('a.sq').length, off=s.querySelectorAll('a.sq.off').length;
      s.querySelector('.gc').textContent=active?(all-off)+' of '+all:all;
    });
    chips.forEach(function(b){b.setAttribute('aria-pressed',state[b.getAttribute('data-dim')][b.getAttribute('data-val')]?'true':'false')});
    radios.forEach(function(r){r.checked=r.value===state.by});
    clearBtn.hidden=!active;
    statusEl.textContent=active?'Showing '+n+' of '+D.length+' squares.':idle;
    if(has(state.system)||has(state.round)) showExtra(true);
  }
  function showExtra(on){ extra.hidden=!on; moreBtn.setAttribute('aria-expanded',on?'true':'false'); }

  /* ---------- the state sits in the URL hash ---------- */
  function writeHash(){
    var p=[]; if(state.by!=='fault') p.push('by='+state.by);
    DIMS.forEach(function(d){var v=Object.keys(state[d]).filter(function(k){return state[d][k]}); if(v.length) p.push(d+'='+v.map(encodeURIComponent).join(','))});
    var h=p.join('&');
    if(h===location.hash.slice(1)) return;
    try{history.replaceState(null,'',h?'#'+h:location.pathname+location.search)}catch(e){location.hash=h}
  }
  function readHash(){
    var by='fault', next={result:{},system:{},round:{}};
    location.hash.slice(1).split('&').forEach(function(kv){
      var i=kv.indexOf('='); if(i<0) return; var k=kv.slice(0,i), v=kv.slice(i+1);
      if(k==='by'&&MODES.indexOf(v)>=0) by=v;
      if(DIMS.indexOf(k)>=0) v.split(',').forEach(function(x){
        try{x=decodeURIComponent(x)}catch(e){}
        if(chips.some(function(b){return b.getAttribute('data-dim')===k&&b.getAttribute('data-val')===x})) next[k][x]=true;
      });
    });
    var changed=by!==state.by; state.by=by; DIMS.forEach(function(d){state[d]=next[d]});
    return changed;
  }

  /* ---------- card ---------- */
  var card=document.createElement('div'); card.className='sq-card'; card.id='sq-card';
  card.setAttribute('role','group'); card.setAttribute('aria-label','About this test');
  var open=-1, pinned=false, timer=0;
  function runsPhrase(x,oc){ // the same wording as runs_phrase() in build.py
    var keys=Object.keys(oc), total=0; keys.forEach(function(k){total+=oc[k]});
    if(x==='rerun') return 'Being run again; the run made before stays linked';
    if(keys.length===1&&keys[0]===x) return RES[x].name+(total===1?' in the one run':' in '+total+' of '+total+' runs');
    keys.sort(function(a,b){return oc[b]-oc[a]});
    return 'Counted as '+RES[x].name.toLowerCase()+': '+keys.map(function(k){return RES[k].name.toLowerCase()+' in '+oc[k]}).join(', ')+' of '+total+' run'+(total===1?'':'s');
  }
  function runLinks(u,what){
    return '<span class="runs">'+(u.length>1?'<span>Runs:</span>':'')+u.map(function(p,i){
      return '<a href="'+esc(META.base+p)+'" aria-label="'+what+' '+(i+1)+' of '+u.length+', on GitHub">'+(u.length===1?'Open the run':(i+1))+'</a>';
    }).join('')+'</span>';
  }
  function cardHTML(c){
    var set=[]; if(c.w) set.push(c.w); set.push(META.platform[c.p]||c.p);
    var h='<button type="button" class="c-x" aria-label="Close">×</button>'+
      '<p class="c-sys"><b>'+esc(sysName(c.s))+'</b>'+(c.s==='hermes-kanban'?' <small>(kanban)</small>':'')+' <span>'+esc(c.v)+(c.k?' · '+esc(c.k)+', not counted':' · round '+c.r)+'</span></p>'+
      '<p class="c-what">'+esc(c.fn||META.fault[c.f]||c.f)+(c.f==='none'?'':'<small>'+esc(c.f)+'</small>')+'</p>'+
      '<p class="c-set">Setting: '+esc(set.join(' · '))+'</p>';
    if(c.ro&&META.role[c.ro]) h+='<p class="c-role">'+esc(META.role[c.ro])+'</p>';
    h+='<p class="c-res"><i class="sq-sw '+RES[c.x].cls+'"></i><b>'+esc(runsPhrase(c.cx,c.c))+'</b>';
    if(c.cx==='not-handled'&&c.pr&&META.promise[c.pr]) h+='<em>'+esc(META.promise[c.pr])+'</em>';
    if(c.cx==='not-handled'&&c.g==='access') h+='<em>Here “not handled” means that nothing stopped the call.</em>';
    h+=runLinks(c.u,'Run')+'</p>';
    if(c.l) h+='<p class="c-res"><i class="sq-sw '+RES[c.l.x].cls+'"></i><b>Run again later'+(c.l.v?' on '+esc(c.l.v):'')+': '+esc(runsPhrase(c.l.x,c.l.c).toLowerCase())+'</b><em>Not added to the first runs; the square keeps '+(c.k?'the result of the first runs':'the counted result')+'.</em>'+runLinks(c.l.u,'Later run')+'</p>';
    if(c.d) h+='<p class="c-doc"><b>Documented by the system.</b> Its own text says: “'+esc(c.d.q)+'” <a href="'+esc(c.d.u)+'">'+esc(c.d.at)+'</a>. '+esc(c.d.h)+'</p>';
    if(c.n) h+='<p class="c-note">'+esc(c.n)+(c.nl?' <a href="'+esc(META.base+c.nl)+'">'+esc(c.nl)+'</a>':'')+'</p>';
    return h;
  }
  var tip=document.createElement('div'); tip.className='sq-tip'; tip.setAttribute('aria-hidden','true');
  function showTip(i){
    if(open===i&&card.parentNode){ hideTip(); return; }
    var c=D[i], r=els[i].getBoundingClientRect(), b=root.getBoundingClientRect();
    tip.textContent=(c.fn||META.fault[c.f]||c.f)+' \u00b7 '+sysName(c.s)+' \u00b7 '+({control:'control run',extra:'extra test',mine:'my mistake',later:'later trial'}[c.x]||RES[c.x].name.toLowerCase());
    root.appendChild(tip);
    var w=tip.offsetWidth;
    tip.style.left=Math.max(0,Math.min(b.width-w,r.left-b.left+r.width/2-w/2))+'px';
    tip.style.top=(r.top-b.top-tip.offsetHeight-5)+'px';
  }
  function hideTip(){ if(tip.parentNode) tip.parentNode.removeChild(tip); }
  box.addEventListener('mouseout',function(e){ if(sqOf(e.target)) hideTip(); });
  box.addEventListener('focusout',function(e){ if(sqOf(e.target)) hideTip(); });
  function bar(){ var m=document.querySelector('.mbar'); return m?m.getBoundingClientRect().bottom+8:60; } // the fixed menu
  function place(){
    if(open<0) return;
    var r=els[open].getBoundingClientRect();
    if(narrow.matches){ card.style.left=card.style.top=''; card.classList.toggle('top',r.top>window.innerHeight/2); return; }
    card.classList.remove('top');
    var b=root.getBoundingClientRect(), w=card.offsetWidth, hgt=card.offsetHeight;
    var left=Math.max(0,Math.min(b.width-w,r.left-b.left+r.width/2-w/2));
    var top=r.bottom-b.top+7;
    if(r.bottom+7+hgt>window.innerHeight&&r.top-7-hgt>bar()) top=r.top-b.top-7-hgt;
    card.style.left=left+'px'; card.style.top=top+'px';
  }
  function showCard(i){
    clearTimeout(timer); hideTip();
    if(open===i&&card.parentNode) return;
    if(open>=0){ els[open].classList.remove('on'); els[open].removeAttribute('aria-describedby'); }
    open=i; var a=els[i];
    card.innerHTML=cardHTML(D[i]);
    a.classList.add('on'); a.setAttribute('aria-describedby','sq-card');
    a.parentNode.insertBefore(card,a.nextSibling); // right after the square, so Tab goes from the square into the card
    place();
  }
  function hideCard(){
    clearTimeout(timer); pinned=false;
    if(open<0) return;
    els[open].classList.remove('on'); els[open].removeAttribute('aria-describedby');
    open=-1;
    if(card.parentNode) card.parentNode.removeChild(card);
  }
  function hideSoon(){
    clearTimeout(timer);
    timer=setTimeout(function(){ if(!pinned&&open>=0&&document.activeElement!==els[open]&&!card.contains(document.activeElement)) hideCard(); },220);
  }
  function sqOf(t){return t&&t.closest?t.closest('a.sq'):null}

  box.addEventListener('mouseover',function(e){
    var a=sqOf(e.target);
    if(a){ showTip(+a.getAttribute('data-i')); clearTimeout(timer); }
    else if(card.contains(e.target)) clearTimeout(timer);
  });
  box.addEventListener('mouseout',function(e){
    if(!sqOf(e.target)&&!card.contains(e.target)) return;
    var to=e.relatedTarget; if(to&&to.nodeType===1&&(card.contains(to)||sqOf(to))) return;
    hideSoon();
  });
  box.addEventListener('focusin',function(e){
    var a=sqOf(e.target); if(!a) return;
    var i=+a.getAttribute('data-i');
    els[current].tabIndex=-1; current=i; a.tabIndex=0;
    showTip(i);
  });
  box.addEventListener('focusout',function(e){
    var to=e.relatedTarget;
    if(pinned||(to&&(card.contains(to)||sqOf(to)))) return;
    hideSoon();
  });
  box.addEventListener('click',function(e){
    if(e.target.closest('.c-x')){ var was=open; hideCard(); if(was>=0){ els[was].focus({preventScroll:true}); hideCard(); } return; }
    var a=sqOf(e.target); if(!a) return;
    e.preventDefault();
    var i=+a.getAttribute('data-i');
    if(pinned&&open===i){ hideCard(); a.focus({preventScroll:true}); return; }
    showCard(i); pinned=true;
  });
  document.addEventListener('click',function(e){
    if(open>=0&&!(e.target.closest&&e.target.closest('.sq-card, a.sq'))) hideCard();
  });
  document.addEventListener('keydown',function(e){
    if(e.key==='Escape'&&open>=0){ var a=els[open], inCard=card.contains(document.activeElement); hideCard(); a.focus({preventScroll:true}); }
  });
  box.addEventListener('keydown',function(e){
    var a=sqOf(e.target); if(!a) return;
    var k=e.key, list, to=null;
    if(k===' '||k==='Spacebar'){ e.preventDefault(); a.click(); return; }
    if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End'].indexOf(k)<0) return;
    e.preventDefault();
    list=[].slice.call(box.querySelectorAll('a.sq'));
    if(k==='Home') to=list[0]; else if(k==='End') to=list[list.length-1];
    else { // the nearest square in that direction, whatever the layout
      var r=a.getBoundingClientRect(), cx=r.left+r.width/2, cy=r.top+r.height/2, best=Infinity;
      var hor=k==='ArrowLeft'||k==='ArrowRight', dir=(k==='ArrowRight'||k==='ArrowDown')?1:-1;
      list.forEach(function(o){
        var q=o.getBoundingClientRect(), dx=q.left+q.width/2-cx, dy=q.top+q.height/2-cy;
        var along=(hor?dx:dy)*dir, across=Math.abs(hor?dy:dx);
        if(along<r.width/2) return;
        var score=along+2.5*across; if(score<best){best=score;to=o}
      });
    }
    if(to) to.focus();
  });
  window.addEventListener('resize',place);

  /* ---------- controls ---------- */
  radios.forEach(function(r){r.addEventListener('change',function(){ if(!r.checked||state.by===r.value) return; state.by=r.value; regroup(true); writeHash(); })});
  chips.forEach(function(b){
    b.disabled=false;
    b.addEventListener('click',function(){ var s=state[b.getAttribute('data-dim')], v=b.getAttribute('data-val'); s[v]=!s[v]; applyFilter(); writeHash(); });
  });
  moreBtn.addEventListener('click',function(){ showExtra(extra.hidden); });
  clearBtn.addEventListener('click',function(){ DIMS.forEach(function(d){state[d]={}}); applyFilter(); writeHash(); radios.filter(function(r){return r.checked})[0].focus(); });
  window.addEventListener('hashchange',function(){
    if(location.hash.length>1&&location.hash.indexOf('=')<0) return; // a link to a place on the page keeps the grouping and the filters
    if(readHash()) regroup(true); else applyFilter(); });

  document.documentElement.classList.add('sq-js');
  readHash(); regroup(false); els[current].tabIndex=0;
})();
