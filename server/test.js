// node --test test.js (from server/). The Worker against real SQL (node:sqlite) and a Map for KV.
import assert from "node:assert/strict";
import { copyFileSync, mkdtempSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import test from "node:test";

import { deploy } from "./deploy.js";
import { restore, save } from "./backup.js";
import worker from "./worker.js";

function setup() {
  const db = new DatabaseSync(":memory:");
  const migrations = new URL("./migrations/", import.meta.url);
  for (const name of readdirSync(migrations).sort()) db.exec(readFileSync(new URL(name, migrations), "utf8"));
  const files = new Map();
  const statement = (sql, args = []) => ({
    bind: (...more) => statement(sql, more),
    first: async () => db.prepare(sql).get(...args) ?? null,
    all: async () => ({ results: db.prepare(sql).all(...args) }),
    run: async () => ({ meta: { changes: db.prepare(sql).run(...args).changes } }),
  });
  const env = {
    ADMIN_KEY: "letmein",
    DB: { prepare: (sql) => statement(sql) },
    FILES: {
      put: async (k, v) => void files.set(k, v),
      get: async (k) => files.get(k) ?? null,
      delete: async (k) => void files.delete(k),
    },
  };
  const waiting = [];
  const call = async (method, path, { key, body, headers = {} } = {}) => {
    const h = new Headers(headers);
    if (key) h.set("authorization", `Bearer ${key}`);
    const request = new Request(`https://market.test${path}`, { method, headers: h, body });
    const response = await worker.fetch(request, env, { waitUntil: (p) => waiting.push(p) });
    await Promise.all(waiting.splice(0));
    return response;
  };
  return { call, files, env, db };
}

const ZOE = "a".repeat(64), STRANGER = "b".repeat(64);
const IMAGE = new Uint8Array([..."RIFF\x04\x00\x00\x00WEBPxx"].map((c) => c.charCodeAt(0)));

async function upload(meta, { sheet = IMAGE, thumb = IMAGE } = {}) {
  const form = new FormData();
  form.set("meta", JSON.stringify({ name: "olive", species: "cat", creator: "Zoé", agreed: true, config: {}, ...meta }));
  form.set("sheet", new Blob([sheet]), "sheet.webp");
  form.set("thumb", new Blob([thumb]), "thumb.webp");
  const encoded = new Response(form);
  const body = await encoded.arrayBuffer();
  return { body, headers: { "content-type": encoded.headers.get("content-type"), "content-length": String(body.byteLength) } };
}

const share = async (call, key, meta, parts) => call("POST", "/pets", { key, ...(await upload(meta, parts)) });
const catalog = async (call) => (await call("GET", "/catalog")).json();
test("a shared pet is listed at once and can be downloaded", async () => {
  const { call } = setup();
  assert.equal((await share(call, ZOE, { config: { flip: ["idle"], from: "junk" } })).status, 200);
  const [pet] = (await catalog(call)).pets;
  assert.equal(pet.by, "Zoé");
  assert.deepEqual(pet.config, { flip: ["idle"] });
  assert.equal((await call("GET", `/sheet/${pet.id}/${pet.version}`)).status, 200);
  assert.equal((await catalog(call)).pets[0].downloads, 1);
  const look = await call("GET", `/sheet/${pet.id}/${pet.version}?look=1`);
  assert.deepEqual(new Uint8Array(await look.arrayBuffer()), IMAGE);
  assert.equal((await catalog(call)).pets[0].downloads, 1, "looking isn't downloading");
});

test("sharing again updates the listing, renamed or not, and drops the old files", async () => {
  const { call, files } = setup();
  const first = await (await share(call, ZOE, {})).json();
  const again = await (await share(call, ZOE, {})).json();
  assert.equal(again.id, first.id);
  const renamed = await (await share(call, ZOE, { id: first.id, name: "tom" })).json();
  assert.equal(renamed.id, first.id);
  assert.equal(files.size, 2);
  await share(call, ZOE, { name: "rascal" });
  assert.equal((await share(call, ZOE, { id: first.id, name: "rascal" })).status, 409);
});

test("a bio is listed; an app that knows nothing of it keeps it, an empty one clears it", async () => {
  const { call } = setup();
  const bio = async () => (await catalog(call)).pets[0].bio;
  await share(call, ZOE, {});
  assert.deepEqual(await bio(), {});
  const likes = "\u{1F469}\u200d\u{1F680}".repeat(20);  // 60 characters, more in UTF-16
  await share(call, ZOE, { bio: { text: " Steals\nsocks ", character: " ", likes, evil: "x" } });
  assert.deepEqual(await bio(), { text: "Steals socks", likes });
  await share(call, ZOE, {});
  assert.deepEqual(await bio(), { text: "Steals socks", likes });
  const { creators } = await (await call("GET", "/admin/list", { key: "letmein" })).json();
  assert.deepEqual(creators[0].pets[0].bio, { text: "Steals socks", likes });
  await share(call, ZOE, { bio: {} });
  assert.deepEqual(await bio(), {});
});

test("nobody touches another creator's pet", async () => {
  const { call } = setup();
  const mine = await (await share(call, ZOE, {})).json();
  const theirs = await (await share(call, STRANGER, { id: mine.id, creator: "Zoé" })).json();
  assert.notEqual(theirs.id, mine.id);
  assert.equal((await call("DELETE", `/pets/${mine.id}`, { key: STRANGER })).status, 404);
  assert.equal((await call("DELETE", `/pets/${mine.id}`)).status, 401);
  assert.equal((await call("DELETE", `/pets/${mine.id}`, { key: ZOE })).status, 200);
});

test("bad uploads are refused", async () => {
  const { call, files } = setup();
  const png = new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 0]);
  for (const [meta, parts] of [
    [{ agreed: false }], [{ name: "../evil" }], [{ species: "A B" }], [{ creator: " " }], [{ creator: "a‮b" }],
    [{ bio: "hi" }], [{ bio: null }], [{ bio: ["hi"] }], [{ bio: { text: 3 } }], [{ bio: { text: "a".repeat(141) } }],
    [{ bio: { likes: "a".repeat(61) } }], [{ bio: { character: "a\u0007b" } }], [{ bio: { text: "a\u202eb" } }],
    [{ config: { flip: 3 } }], [{}, { sheet: png }], [{}, { thumb: new Uint8Array(300_000) }],
  ]) {
    assert.equal((await share(call, ZOE, meta, parts)).status, 400, JSON.stringify(meta));
  }
  assert.equal((await share(call, "short", {})).status, 401);
  assert.equal((await share(call, ZOE, {}, { sheet: new Uint8Array(2_400_000) })).status, 413);
  assert.equal(files.size, 0);
});

test("families list the pets that are still shared", async () => {
  const { call } = setup();
  const a = await (await share(call, ZOE, {})).json();
  const b = await (await share(call, ZOE, { name: "rascal" })).json();
  const family = (key, pets) => call("POST", "/families",
    { key, body: JSON.stringify({ name: "Night owls", creator: "Zoé", agreed: true, pets }) });
  assert.equal((await family(ZOE, ["nope"])).status, 400);
  const made = await (await family(ZOE, [a.id, b.id])).json();
  assert.deepEqual((await catalog(call)).families[0].pets, [a.id, b.id]);
  await call("DELETE", `/pets/${a.id}`, { key: ZOE });
  assert.deepEqual((await catalog(call)).families[0].pets, [b.id]);
  assert.equal((await call("DELETE", `/families/${made.id}`, { key: STRANGER })).status, 404);
  assert.equal((await call("DELETE", `/families/${made.id}`, { key: ZOE })).status, 200);
});

test("a flood of new pets is stopped for a day, updates still pass", async () => {
  const { call, db } = setup();
  for (let i = 0; i < 100; i++) assert.equal((await share(call, STRANGER, { name: `p${i}` })).status, 200);
  assert.equal((await share(call, ZOE, {})).status, 429);
  assert.equal((await share(call, STRANGER, { name: "p1" })).status, 200);
  db.exec("UPDATE pets SET created = created - 86400001");  // a day later
  assert.equal((await share(call, ZOE, {})).status, 200);
});

test("moderation needs the password, and removing a creator removes everything", async () => {
  const { call, files, env } = setup();
  await share(call, STRANGER, { creator: "Spam" });
  assert.equal((await call("GET", "/admin/list", { key: "wrong" })).status, 401);
  env.ADMIN_KEY = undefined;
  assert.equal((await call("GET", "/admin/list", { key: "" })).status, 401);
  env.ADMIN_KEY = "letmein";
  const { creators } = await (await call("GET", "/admin/list", { key: "letmein" })).json();
  assert.equal(creators[0].pets[0].name, "olive");
  await call("DELETE", `/admin/creators/${creators[0].id}`, { key: "letmein" });
  assert.equal(files.size, 0);
  assert.deepEqual((await (await call("GET", "/admin/list", { key: "letmein" })).json()).creators, []);
});

test("deploying finds the database and storage by name, and makes them only the first time", () => {
  const here = mkdtempSync(join(tmpdir(), "deploy-"));
  copyFileSync(new URL("./wrangler.toml", import.meta.url), join(here, "wrangler.toml"));
  const dbs = [], spaces = [], calls = [];
  const wrangler = (args, input) => {
    const command = args.slice(0, args[0] === "kv" ? 3 : 2).join(" ");
    calls.push([command, input]);
    if (command === "d1 list") return JSON.stringify(dbs);
    if (command === "d1 create") dbs.push({ name: args[2], uuid: "db-1" });
    if (command === "kv namespace list") return JSON.stringify(spaces);
    if (command === "kv namespace create") spaces.push({ title: args[3], id: "kv-1" });
    return args[0] === "deploy" ? "Deployed\n  https://desktop-pets-market.someone.workers.dev\n" : "";
  };
  for (let i = 0; i < 2; i++) {
    assert.equal(deploy(wrangler, "a long password", here), "https://desktop-pets-market.someone.workers.dev");
  }
  assert.equal(calls.filter(([c]) => c.endsWith("create")).length, 2);
  const order = calls.map(([c]) => c);
  assert.ok(order.indexOf("d1 migrations") < order.indexOf("deploy -c"), "the database is ready before the code");
  assert.ok(calls.some(([c, input]) => c === "secret put" && input === "a long password"));
  const config = readFileSync(join(here, "wrangler.deploy.toml"), "utf8");
  assert.match(config, /database_id = "db-1"/);
  assert.match(config, /binding = "FILES"\nid = "kv-1"/);
  assert.throws(() => deploy(wrangler, "short", here), /12 characters/);
});

const as = (server) => (method, path, body) => server.call(method, path, { key: "letmein", body });

test("a backup brings back what was lost, and never overwrites what is there", async () => {
  const old = setup();
  const a = await (await share(old.call, ZOE, { config: { flip: "all" }, bio: { text: "hi" } })).json();
  await (await share(old.call, ZOE, { name: "rascal" })).json();
  await old.call("POST", "/families",
    { key: ZOE, body: JSON.stringify({ name: "Owls", creator: "Zoé", agreed: true, pets: [a.id] }) });
  const folder = mkdtempSync(join(tmpdir(), "backup-"));
  assert.deepEqual(await save(as(old), folder), { creators: 1, pets: 2, families: 1, files: 4, missing: 0 });

  const fresh = setup();
  assert.deepEqual(await restore(as(fresh), folder), { creators: 1, pets: 2, families: 1, files: 4 });
  assert.deepEqual(await catalog(fresh.call), await catalog(old.call));
  assert.equal((await fresh.call("GET", `/sheet/${a.id}/${a.version}`)).status, 200);
  assert.deepEqual(await restore(as(fresh), folder), { creators: 0, pets: 0, families: 0, files: 0 });

  await old.call("DELETE", `/admin/pets/${a.id}`, { key: "letmein" });
  await share(old.call, ZOE, { name: "rascal", creator: "Renamed" });
  assert.deepEqual(await restore(as(old), folder), { creators: 0, pets: 1, families: 0, files: 2 });
  const after = await catalog(old.call);
  assert.equal(after.pets.length, 2);
  assert.ok(after.pets.every((p) => p.by === "Renamed"), "the newer name stays");
});

test("a backup from before bios still comes back", async () => {
  const old = setup(), fresh = setup();
  await share(old.call, ZOE, { bio: { text: "hi" } });
  const folder = mkdtempSync(join(tmpdir(), "backup-"));
  await save(as(old), folder);
  const file = join(folder, "records.json"), records = JSON.parse(readFileSync(file, "utf8"));
  delete records.pets[0].bio;
  writeFileSync(file, JSON.stringify(records));
  assert.deepEqual(await restore(as(fresh), folder), { creators: 1, pets: 1, families: 0, files: 2 });
  assert.deepEqual((await catalog(fresh.call)).pets[0].bio, {});
});

test("backups need the password and only take known tables", async () => {
  const { call } = setup();
  assert.equal((await call("GET", "/admin/export", { key: ZOE })).status, 401);
  assert.equal((await call("PUT", `/admin/files/sheet/${"0".repeat(36)}/00000000`, { body: IMAGE })).status, 401);
  for (const table of ["sqlite_master", "constructor", "__proto__"]) {
    const body = JSON.stringify({ table, rows: [] });
    assert.equal((await call("POST", "/admin/import", { key: "letmein", body })).status, 400, table);
  }
});

test("a backup holds every column the migrations made", async () => {
  const { call, db } = setup();
  const a = await (await share(call, ZOE, {})).json();
  await call("POST", "/families",
    { key: ZOE, body: JSON.stringify({ name: "Owls", creator: "Zoé", agreed: true, pets: [a.id] }) });
  const data = await (await call("GET", "/admin/export", { key: "letmein" })).json();
  for (const table of ["creators", "pets", "families"]) {
    const columns = db.prepare(`PRAGMA table_info(${table})`).all().map((c) => c.name);
    assert.deepEqual(Object.keys(data[table][0]).sort(), columns.sort(), table);
  }
});
