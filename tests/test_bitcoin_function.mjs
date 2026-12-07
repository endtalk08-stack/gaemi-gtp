import test from 'node:test';
import assert from 'node:assert/strict';
import {onRequestGet} from '../functions/market/bitcoin.js';

test('Bitcoin quotes keep USD 24h and KRW UTC-day bases separate', async () => {
  const original=globalThis.fetch;
  const calls=[];
  globalThis.fetch=async (url)=>{ calls.push(url);return Response.json(url.includes('coinbase')
    ? {last:'50000',open:'40000'} : [{trade_price:70000000,prev_closing_price:68000000,trade_timestamp:Date.now()}]); };
  try {
    const read=currency=>onRequestGet({request:new Request('https://site.test/market/bitcoin?currency='+currency)});
    const usd=await(await read('USD')).json(),krw=await(await read('KRW')).json();
    assert.equal(usd.price,50000);assert.equal(usd.change_pct,25);assert.equal(usd.change_basis,'24h');
    assert.equal(usd.quote_at,null,'retrieval time must not be advertised as trade time');
    assert.equal(krw.price,70000000);assert.equal(krw.change_basis,'UTC day');assert.ok(krw.quote_at);
    assert.equal((await read('EUR')).status,400);assert.equal(calls.length,2);
    globalThis.fetch=async()=>Response.json({last:'NaN',open:1});
    assert.equal((await read('USD')).status,502);
    globalThis.fetch=async()=>{throw new Error('offline');};
    assert.equal((await read('KRW')).status,502);
  } finally {globalThis.fetch=original;}
});
