(() => {
  const button = document.getElementById('fortuneMenuItem');
  const area = document.getElementById('chatArea');
  if (!button || !area) return;
  function openFortune() {
    window.GaemiGTPChatTools?.closeMenu?.();
    const existing = area.querySelector('[data-chat-tool-message="fortune"]');
    if (existing) { existing.scrollIntoView?.({behavior:'smooth',block:'nearest'}); return; }
    const text = window.GaemiGTPDailyFortune?.buildDailyFortune?.();
    if (!text) return;
    const widget = document.createElement('section');
    widget.className = 'memo-pad-message';
    widget.dataset.chatToolMessage = 'fortune';
    widget.setAttribute('aria-label','떡상운세');
    widget.innerHTML = '<div class="memo-pad-card"><div class="memo-pad-head"><div><h2 class="memo-pad-title">떡상운세</h2><p class="memo-pad-subtitle">오늘의 재미용 운세</p></div><button type="button" class="chat-tool-close" data-chat-tool-close aria-label="떡상운세 닫기" title="닫기"><i data-lucide="x" aria-hidden="true"></i></button></div><div class="fortune-content"><p class="gtp-chat-copy whitespace-pre-line"></p></div></div>';
    const body = widget.querySelector('.fortune-content p');
    body.textContent = text;
    area.appendChild(widget);
    window.GaemiGTPFirstReplyActions?.appendFirstReplyActions?.(body,text,'fortune','떡상운세');
    window.lucide?.createIcons?.();
    widget.scrollIntoView?.({behavior:'smooth',block:'nearest'});
  }
  button.addEventListener('click',openFortune);
})();
