/* Shared read-only news interface. Consumers never own polling or broadcast state. */
(function () {
  'use strict';
  let readSource = () => [];
  let subscribers = 0;
  const eventNames = ['gaemi:us-news-ai', 'gaemi:news-data-changed'];

  function getItems() {
    const rows = readSource();
    // News is JSON data. Return detached records so a consumer cannot mutate
    // the original articles, nested metadata, filters, or broadcast queue.
    return JSON.parse(JSON.stringify(Array.isArray(rows) ? rows : []));
  }

  function getLatest() {
    return getItems()[0] || null;
  }

  function subscribe(listener) {
    if (typeof listener !== 'function') return () => {};
    const onChange = () => listener(getItems());
    eventNames.forEach(name => window.addEventListener(name, onChange));
    subscribers++;
    window.dispatchEvent(new CustomEvent('gaemi:news-consumers-change'));
    let closed = false;
    return () => {
      if (closed) return;
      closed = true;
      eventNames.forEach(name => window.removeEventListener(name, onChange));
      subscribers--;
      window.dispatchEvent(new CustomEvent('gaemi:news-consumers-change'));
    };
  }

  // The existing article owner supplies the current normalized snapshot.
  // A standalone archive/provider can replace it later without changing Chat.
  function registerReader(reader) {
    if (typeof reader !== 'function') return;
    readSource = reader;
    notify();
  }

  function notify() {
    window.dispatchEvent(new CustomEvent('gaemi:news-data-changed'));
  }

  window.GaemiGTPNewsData = Object.freeze({ getItems, getLatest, subscribe, registerReader, notify, hasSubscribers: () => subscribers > 0 });
}());
