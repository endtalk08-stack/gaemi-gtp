// Keep the ticker and the article's related issue on the same displayed keyword.
export function financialJuiceDisplayKeyword(raw, keyword) {
  if (!keyword) return '';
  if (raw.headline_keyword_includes_subject === true) return keyword;
  const title = typeof raw.title === 'string' ? raw.title.trim() : '';
  const speaker = /^((?:연준\s+[^:：,]{1,22}\s+(?:이사|의장|부의장|위원)|[^:：,]{1,18}\s+(?:연준\s+(?:이사|의장|부의장|위원)|연은\s+총재)))\s*[:：]/u.exec(title)?.[1];
  const subject = (typeof raw.wire_subject === 'string' ? raw.wire_subject.trim().slice(0, 32) : '') || speaker;
  if (!subject) return keyword;
  const alreadyNamed = [subject, speaker].some(name => name && keyword.startsWith(name)
    && /^(?:$|[\s,:·]|[은는이가](?:$|\s))/.test(keyword.slice(name.length)));
  return alreadyNamed ? keyword : subject + ', ' + keyword;
}
