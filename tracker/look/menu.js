/* marks the block of the home page that is on the screen in the fixed menu */
(function(){
  var links=[].slice.call(document.querySelectorAll('.menu .btn[data-b]')), blocks=links.map(function(a){return document.getElementById(a.getAttribute('data-b'))});
  if(!blocks.length||!blocks[0]) return;
  var bar=document.querySelector('.mbar'), tick=false;
  function mark(){
    tick=false;
    var line=bar.getBoundingClientRect().bottom+24, cur=-1;
    blocks.forEach(function(b,i){ if(b.getBoundingClientRect().top<=line) cur=i; });
    if(window.innerHeight+window.scrollY>=document.documentElement.scrollHeight-2) cur=blocks.length-1;
    links.forEach(function(a,i){ if(i===cur) a.setAttribute('aria-current','location'); else a.removeAttribute('aria-current'); });
  }
  window.addEventListener('scroll',function(){ if(!tick){ tick=true; requestAnimationFrame(mark); } },{passive:true});
  window.addEventListener('resize',mark); mark();
})();
