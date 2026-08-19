
(function(){
  var LS_NS = 'enum-audit-2026-08-17';
  var authorEl = document.getElementById('author');
  var savedAuthor = localStorage.getItem(LS_NS + ':author');
  if (savedAuthor) authorEl.value = savedAuthor;
  authorEl.addEventListener('input', function(){
    localStorage.setItem(LS_NS + ':author', authorEl.value.trim());
  });

  function getAuthor(){
    return (authorEl.value.trim()) || '待填';
  }
  function keyOf(cardId){ return LS_NS + ':' + cardId; }
  function load(cardId){
    try{ return JSON.parse(localStorage.getItem(keyOf(cardId)) || '[]'); }
    catch(e){ return []; }
  }
  function save(cardId, list){
    localStorage.setItem(keyOf(cardId), JSON.stringify(list));
  }
  function esc(s){
    return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  }
  function fmtTime(iso){
    var d = new Date(iso);
    function p(n){ return (n<10?'0':'')+n; }
    return d.getFullYear()+'-'+p(d.getMonth()+1)+'-'+p(d.getDate())+' '+p(d.getHours())+':'+p(d.getMinutes());
  }
  function render(card){
    var cardId = card.id;
    var box = card.querySelector('.notes');
    var list = load(cardId);
    box.querySelectorAll('.note-item').forEach(function(el){ el.remove(); });
    list.forEach(function(n, i){
      var item = document.createElement('div');
      item.className = 'note-item';
      item.innerHTML = '<div class="meta">' + esc(n.author) + ' · ' + fmtTime(n.t) + '</div>' +
        '<div>' + esc(n.text).replace(/\n/g,'<br>') + '</div>' +
        '<button class="del" title="删除" onclick="delNote(\'' + cardId + '\',' + i + ')">×</button>';
      var actions = box.querySelector('.n-actions');
      box.insertBefore(item, actions);
    });
  }
  function addEditor(card){
    var box = card.querySelector('.notes');
    var editor = box.querySelector('.n-editor');
    var actions = box.querySelector('.n-actions');
    if (editor) return; // 已存在编辑区
    var div = document.createElement('div');
    div.className = 'n-editor';
    div.setAttribute('contenteditable','true');
    div.setAttribute('data-ph','输入批注内容，Enter 保存，Esc 取消…');
    div.textContent = '';
    box.insertBefore(div, actions);
    actions.classList.add('show');
    actions.querySelector('.n-save').setAttribute('data-card', card.id);
    div.focus();
    div.addEventListener('keydown', function(e){
      if (e.key === 'Enter' && !e.shiftKey){ e.preventDefault(); saveNote(card.id, div, actions); }
      else if (e.key === 'Escape'){ cancelEditor(card); }
    });
    if (div.getAttribute('data-ph')){
      // 用 ::before 展示 placeholder，避免把占位符写进正文
      div.dataset.ph = div.getAttribute('data-ph');
    }
  }
  function saveNote(cardId, editor, actions){
    var text = (editor.textContent || '').trim();
    if (!text){ cancelEditor(document.getElementById(cardId)); return; }
    var list = load(cardId);
    list.push({ t: new Date().toISOString(), author: getAuthor(), text: text });
    save(cardId, list);
    render(document.getElementById(cardId));
  }
  function cancelEditor(card){
    var box = card.querySelector('.notes');
    var editor = box.querySelector('.n-editor');
    if (editor) editor.remove();
    box.querySelector('.n-actions').classList.remove('show');
  }
  function initCard(card){
    if (!card.querySelector('.notes')){
      var ns = document.createElement('div');
      ns.className = 'notes';
      ns.innerHTML = '<div class="nh">领导批注</div>' +
        '<div class="n-actions"><button class="n-save">保存</button><button class="n-cancel">取消</button></div>' +
        '<button class="addnote">＋ 添加批注</button>';
      card.appendChild(ns);
      var addBtn = ns.querySelector('.addnote');
      addBtn.addEventListener('click', function(){ addEditor(card); });
      ns.querySelector('.n-save').addEventListener('click', function(){
        var editor = card.querySelector('.n-editor');
        if (editor) saveNote(card.id, editor, ns.querySelector('.n-actions'));
      });
      ns.querySelector('.n-cancel').addEventListener('click', function(){ cancelEditor(card); });
    }
    render(card);
  }
  document.querySelectorAll('.card').forEach(initCard);
  window.delNote = function(cardId, i){
    var list = load(cardId);
    list.splice(i, 1);
    save(cardId, list);
    render(document.getElementById(cardId));
  };
  window.exportNotes = function(){
    var lines = ['枚举值对齐审计报告 · 批注导出 · ' + new Date().toLocaleString('zh-CN'), '===================='];
    document.querySelectorAll('.card').forEach(function(card){
      var title = card.querySelector('h2').textContent;
      var list = load(card.id);
      lines.push(''); lines.push('【' + title + '】');
      if (!list.length){ lines.push('（无批注）'); }
      list.forEach(function(n){
        lines.push('  [' + n.author + ' ' + fmtTime(n.t) + '] ' + n.text);
      });
    });
    document.getElementById('modalText').value = lines.join('\n');
    document.getElementById('mask').classList.add('show');
    document.getElementById('modal').classList.add('show');
  };
  window.closeModal = function(){
    document.getElementById('mask').classList.remove('show');
    document.getElementById('modal').classList.remove('show');
  };
  window.copyModal = function(){
    var ta = document.getElementById('modalText');
    ta.select();
    try{ document.execCommand('copy'); }catch(e){}
    if (navigator.clipboard && navigator.clipboard.writeText){
      navigator.clipboard.writeText(ta.value).catch(function(){});
    }
  };
})();
