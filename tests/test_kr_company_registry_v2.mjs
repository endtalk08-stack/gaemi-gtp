import test from 'node:test';
import assert from 'node:assert/strict';
import {readKrCompanyRegistry} from '../functions/_lib/kr-company-registry.js';
test('versioned deterministic company metadata preserves intro, canonical labels, exact name and cached read',async()=>{
 const key='private/broadcast-popular/kr-company-profiles-v2.json',reads=[];
 const registry={ok:true,schema_version:2,taxonomy_version:'tv-20270102-11-sector',items:{'211270':{ticker:'211270',name:'AP위성',intro:'위성통신 단말기를 제조한다.',sector_id:'sector_1',sector_label:'커뮤니케이션',theme_ids:['industry_1'],theme_labels:['특수 통신']}}};
 const env={DATA_R2:{get:async k=>{reads.push(k);assert.equal(k,key);return {size:1000,json:async()=>registry};}}};
 const rows=await readKrCompanyRegistry(env);
 assert.deepEqual(rows.get('AP위성').related_sectors,['커뮤니케이션']);assert.deepEqual(rows.get('AP위성').related_themes,['특수 통신']);
 assert.deepEqual(rows.get('AP위성').company_profiles,{'211270':'위성통신 단말기를 제조한다.'});
 assert.deepEqual(await readKrCompanyRegistry(env),rows);assert.deepEqual(reads,[key]);
});
