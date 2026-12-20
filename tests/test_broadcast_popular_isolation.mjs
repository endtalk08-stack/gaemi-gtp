import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import test from 'node:test';
import { servePopularity } from '../functions/broadcast-data/popular/[market].js';

const path = '/broadcast-data/popular/us';
const req = new Request('https://broadcast.example.test' + path);
const now = Date.parse('2026-12-18T21:01:00Z');
const body = {
  ok: true, schema_version: 1, market: 'us', currency: 'USD', window: '1m',
  captured_at: '2026-12-18T21:00:15Z',
  items: Array.from({ length: 10 }, (_, i) => ({rank: i + 1, name: 'Company'})),
};
const config = {
  BROADCAST_POPULAR_READ: '1',
  BROADCAST_POPULAR_ACCESS_HOST: 'broadcast.example.test',
  BROADCAST_POPULAR_ACCESS_ISSUER: 'https://test.cloudflareaccess.com',
  BROADCAST_POPULAR_ACCESS_AUD: 'broadcast-audience',
  BROADCAST_POPULAR_OWNER_EMAIL: 'owner@example.test',
};

test('news HTML does not load the widget or either market/feed endpoint', () => {
  const source = readFileSync('frontend/index.html','utf8');
  const active = source.match(/<script data-broadcast-popular-loader>([\s\S]*?)<\/script>/)[1];
  assert.doesNotMatch(source, /<script src="widgets\/kr-popular/);
  function loads(pathname) {
    const loaded = [];
    const document = {
      head: { appendChild(e) { loaded.push(e.href || e.src); } },
      createElement(tag) { return { tag }; },
    };
    runInNewContext(active, { document, location: { pathname } });
    return loaded;
  }
  assert.deepEqual(loads('/'),[]);
  assert.deepEqual(loads('/index.html'),[]);
  assert.equal(loads('/broadcast').length,2);
  assert.equal(loads('/broadcast').filter(x=>x.endsWith('.js?v=6')).length,1);
  assert.match(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'), /\/broadcast-data\/popular\/us/);
});

test('a disabled or unapproved read never touches any bucket', async () => {
  const bucket = { get() { assert.fail('must not read'); } };
  const news = { get() { assert.fail('news bucket must never be read'); } };
  const env = { ...config, DATA_R2: news, BROADCAST_POPULAR_R2: bucket };
  assert.equal((await servePopularity({request:req, env:{...env, BROADCAST_POPULAR_READ:''},params:{market:'us'}},()=>true,now)).status,404);
  assert.equal((await servePopularity({request:req, env,params:{market:'us'}},()=>false,now)).status,403);
  assert.equal((await servePopularity({request:req, env,params:{market:'../../news'}},()=>true,now)).status,404);
});

test('approved readers only get the fixed broadcast snapshot; old data is labelled', async () => {
  let reads = 0;
  const env = {
    ...config,
    DATA_R2: { get() { assert.fail('news bucket must never be read'); } },
    BROADCAST_POPULAR_R2: { get(key) {
      reads++;
      assert.equal(key, 'v1/us.json');
      return { size: 512, json: () => body };
    }},
  };
  const auth = (_, isolated) => {
    assert.equal(isolated.EDITORIAL_ACCESS_AUD,'broadcast-audience');
    return true;
  };
  const response = await servePopularity({request:req,env,params:{market:'us'}}, auth, now);
  assert.equal(response.status,200);
  assert.equal(response.headers.get('Cache-Control'),'private, no-store');
  const rows = await response.json();
  assert.equal(rows.items.length,10);
  assert.equal(rows.stale,false);
  const aged = await servePopularity({request:req,env,params:{market:'us'}}, auth, now+200_000);
  assert.equal((await aged.json()).stale,true);
  assert.equal(reads,2);
});
