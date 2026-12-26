import test from "node:test";
import assert from "node:assert/strict";
import {webcrypto} from "node:crypto";
import {derive, seal, openRecord, saveChanged, transact} from "../assets/request_backup.mjs";
globalThis.crypto ??= webcrypto;

const salt = crypto.getRandomValues(new Uint8Array(16));
const key = await derive("test-only transient example", salt);
const csv = "example,not-a-live-record\r\nDEMO-A,SIM-01\r\n";

test("authenticated browser round trip, separated scopes, fresh IVs", async () => {
  const saved = await seal("demo",key,salt,csv);
  const other = await seal("demo",key,salt,csv);
  assert.equal(key.extractable,false);
  assert.deepEqual(Object.keys(saved).sort(),["ciphertext","iv","rev","salt"]);
  assert.notDeepEqual(saved.iv,other.iv);
  assert.equal(saved.iv.length,12);
  assert.notEqual(saved.rev,other.rev);
  assert.equal(await openRecord("demo",key,saved),csv);
  await assert.rejects(openRecord("work",key,saved));
  await assert.rejects(openRecord("demo",key,{...saved,rev:other.rev}));
  const wrong = await derive("second-test-only-example",salt);
  await assert.rejects(openRecord("demo",wrong,saved));
  new Uint8Array(saved.ciphertext)[0] ^= 1;
  await assert.rejects(openRecord("demo",key,saved));
});

test("autosave requires a matching session and never saves an empty register", async () => {
  const active = {scope:"demo", key, salt, csv, session:"a",rev:"v1"};
  const data = {scope:"demo",session:"a",csv:csv+"DEMO-A,SIM-02\r\n"};
  const calls = [];
  const save = async (...args) => calls.push(args);
  for (const change of [{scope:"work"},{session:"b"},{csv:""},{csv}])
    await saveChanged(active,{...data,...change},save);
  await saveChanged(null,data,save);
  assert.equal(calls.length,0);
  await assert.rejects(saveChanged(active,data,async () => { throw Error("quota"); }));
  assert.equal(active.csv,csv);
  assert.equal(active.rev,"v1");
  await saveChanged(active,data,save);
  await saveChanged(active,data,save);
  assert.equal(calls.length,1);
  assert.deepEqual(calls[0].slice(0,2),["demo","v1"]);
  assert.equal(await openRecord("demo",key,calls[0][2]),data.csv);
  assert.equal(active.rev,calls[0][2].rev);
});

test("an out-of-date tab can neither overwrite nor delete the other tab's copy", async () => {
  const records = new Map();
  const db = {transaction:(name,mode)=>{
    const tx = {abort(){this.stopped=true; this.onabort();},objectStore:()=>({
      get(scope) {
        const request = {result:records.get(scope)};
        queueMicrotask(()=>{request.onsuccess(); if (!tx.stopped) tx.oncomplete();});
        return request;
      },
      put(record,scope){assert.equal(mode,"readwrite");records.set(scope,record);},
      delete(scope){assert.equal(mode,"readwrite");records.delete(scope);}
    })};
    return tx;
  }};
  await transact(db,"demo",null,{rev:"1"});
  await assert.rejects(transact(db,"demo",null,{rev:"2"}),/conflict/);
  await transact(db,"demo","1",{rev:"2"});
  await assert.rejects(transact(db,"demo","1",{rev:"3"}),/conflict/);
  await assert.rejects(transact(db,"demo","1",null),/conflict/);
  assert.deepEqual(await transact(db,"demo"),{rev:"2"});
  assert.equal(await transact(db,"work"),undefined);
  await transact(db,"demo","2",null);
  assert.equal(await transact(db,"demo"),undefined);
});
