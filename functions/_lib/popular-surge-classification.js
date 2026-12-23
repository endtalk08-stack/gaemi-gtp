// Compose the spoken classification only from saved labels. Never infer a missing theme.
export function popularSurgeClassification(sector, themes, kind='stock') {
  if (typeof sector !== 'string' || !sector.trim()) return '';
  const labels = Array.isArray(themes) ? [...new Set(themes.filter(t => typeof t === 'string' && t.trim()).map(t => t.trim()))] : [];
  if (!labels.length) return '섹터는 ' + sector.trim() + '에 해당한다.';
  return '섹터는 ' + sector.trim() + ', 테마는 ' + labels.join(', ') + ' 관련 ' + (kind === 'etf' ? 'ETF다.' : '종목이다.');
}
