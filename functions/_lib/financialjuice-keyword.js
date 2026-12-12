// Keep the ticker and the article's related issue on the same AI-generated keyword.
// Legacy wire_subject metadata must not prepend a second name.
export function financialJuiceDisplayKeyword(_raw, keyword) {
  return keyword || '';
}
