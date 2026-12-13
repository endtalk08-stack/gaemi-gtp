/* News stock selection, without AI requests, chat or inline charts. */
(function () {
  'use strict';
  function selectStockForNews(stockName, marketSelection = null) {
    const name = String(stockName || '').trim();
    if (!name) return;
    window.dispatchEvent(new CustomEvent('gaemi:news-stock-selected', {
      detail: { name, symbol: String(marketSelection?.symbol || ''), market: String(marketSelection?.market || '') }
    }));
  }
  window.selectStockForNews = selectStockForNews;
}());
