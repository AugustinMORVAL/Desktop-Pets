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

test("a name can have an emoji made of several, but nothing that doesn't show", async () => {
  const { call } = setup();
  for (const creator of ["Zoé \u{1F469}\u200d\u{1F680}", "\u{1F3F3}\uFE0F\u200d\u{1F308}", "\u{1F469}\u{1F3FD}\u200d\u{1F4BB}"]) {
    assert.equal((await share(call, ZOE, { creator })).status, 200, creator);
    assert.equal((await catalog(call)).pets[0].by, creator);
  }
  for (const creator of ["Zo\u200dé", "Zoé\u200d", "\u200d", "\u{1F469}\u200d", "Zo\u202eé", "Zo\u200bé"]) {
    assert.equal((await share(call, ZOE, { creator })).status, 400, JSON.stringify(creator));
  }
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
  assert.deepEqual(await save(as(old), folder), { creators: 1, pets: 2, families: 1, friends: 0, files: 4, missing: 0 });

  const fresh = setup();
  assert.deepEqual(await restore(as(fresh), folder), { creators: 1, pets: 2, families: 1, friends: 0, files: 4 });
  assert.deepEqual(await catalog(fresh.call), await catalog(old.call));
  assert.equal((await fresh.call("GET", `/sheet/${a.id}/${a.version}`)).status, 200);
  assert.deepEqual(await restore(as(fresh), folder), { creators: 0, pets: 0, families: 0, friends: 0, files: 0 });

  await old.call("DELETE", `/admin/pets/${a.id}`, { key: "letmein" });
  await share(old.call, ZOE, { name: "rascal", creator: "Renamed" });
  assert.deepEqual(await restore(as(old), folder), { creators: 0, pets: 1, families: 0, friends: 0, files: 2 });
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
  delete records.pets[0].viewers;  // and from before friends
  delete records.friends;
  writeFileSync(file, JSON.stringify(records));
  assert.deepEqual(await restore(as(fresh), folder), { creators: 1, pets: 1, families: 0, friends: 0, files: 2 });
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
  await befriend(call, ZOE, STRANGER);
  const data = await (await call("GET", "/admin/export", { key: "letmein" })).json();
  const tables = db.prepare("SELECT name FROM sqlite_master WHERE type = 'table'").all().map((t) => t.name);
  assert.deepEqual(Object.keys(data).sort(), tables.sort());
  for (const table of tables) {
    const columns = db.prepare(`PRAGMA table_info(${table})`).all().map((c) => c.name);
    assert.deepEqual(Object.keys(data[table][0]).sort(), columns.sort(), table);
  }
});

// ---------------------------------------------------------------- friends
const TOM = "c".repeat(64), EVA = "d".repeat(64);
const friends = async (call, key) => (await call("GET", "/friends", { key })).json();
const post = (call, key, path, body) => call("POST", path, { key, body: JSON.stringify(body) });
const codeOf = async (call, key, name = "Someone") => (await (await post(call, key, "/friends/code", { name })).json()).code;
const ask = (call, key, code, name = "Someone") => post(call, key, "/friends", { code, name });
const idOf = async (key) => {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(key));
  return Buffer.from(hash).toString("hex").slice(0, 32);
};

/** a and b become friends; b had asked. */
async function befriend(call, a, b) {
  await ask(call, b, await codeOf(call, a));
  assert.equal((await call("POST", `/friends/${await idOf(b)}`, { key: a })).status, 200);
}

/** Every way to learn of a pet, for one person: each must say what it says of a pet that never was. */
async function sees(call, key, pet) {
  const listed = key ? (await friends(call, key)).pets.some((p) => p.id === pet.id) : false;
  const answers = [];
  for (const path of [`/sheet/${pet.id}/${pet.version}`, `/sheet/${pet.id}/${pet.version}?look=1`, `/thumb/${pet.id}/${pet.version}`]) {
    const response = await call("GET", path, { key });
    if (response.status !== 200) {
      const nowhere = await call("GET", path.replace(pet.id, "0".repeat(36)), { key });
      assert.deepEqual([response.status, [...response.headers], await response.text()],
        [404, [...nowhere.headers], await nowhere.text()]);
    }
    answers.push(response.status === 200);
  }
  assert.ok(answers.every((a) => a === listed), "the list and the pictures agree");
  return listed;
}

test("a friend code is random, asks for a name, and a new one keeps the friends", async () => {
  const { call } = setup();
  assert.equal((await call("GET", "/friends")).status, 401);
  assert.equal((await call("GET", "/friends", { key: "junk" })).status, 401);
  assert.deepEqual(await friends(call, ZOE), { code: null, friends: [], requests: [], asked: 0, pets: [] });
  assert.equal((await post(call, ZOE, "/friends/code", {})).status, 400);
  const first = await codeOf(call, ZOE);
  assert.match(first, /^[2-9A-HJ-NP-Z]{10}$/);
  await befriend(call, ZOE, TOM);
  const second = await codeOf(call, ZOE);
  assert.notEqual(second, first);
  assert.equal((await ask(call, EVA, first)).status, 404);
  assert.equal((await ask(call, EVA, ` ${second.slice(0, 5).toLowerCase()}-${second.slice(5)} `)).status, 200);
  const page = await friends(call, ZOE);
  assert.equal(page.code, second);
  assert.equal(page.friends.length, 1);
});

test("a creator id opens nothing: not a code, not a friendship", async () => {
  const { call } = setup();
  await share(call, ZOE, {});
  await codeOf(call, ZOE);
  const { creator } = (await catalog(call)).pets[0];
  assert.equal(creator, await idOf(ZOE));
  assert.equal((await ask(call, EVA, creator)).status, 404);
  assert.equal((await call("POST", `/friends/${creator}`, { key: EVA })).status, 404);
  assert.equal((await call("GET", "/friends", { key: creator })).status, 401);
  assert.equal((await share(call, EVA, { visibility: [creator] })).status, 400);
  assert.doesNotMatch(JSON.stringify(await catalog(call)), /code/);
});

test("whose code it is stays unsaid until they accept", async () => {
  const { call } = setup();
  await share(call, ZOE, { creator: "Zoé" });
  const code = await codeOf(call, ZOE, "Zoé"), zoe = await idOf(ZOE), eva = await idOf(EVA);
  const asked = await ask(call, EVA, code, "Eva");
  assert.deepEqual(await asked.json(), { friends: false });
  const page = await friends(call, EVA);
  assert.deepEqual({ ...page, code: null }, { code: null, friends: [], requests: [], asked: 1, pets: [] });
  // the ids in the catalogue can't be tried one by one to find out
  for (const method of ["POST", "DELETE"]) {
    const [real, nobody] = [await call(method, `/friends/${zoe}`, { key: EVA }), await call(method, `/friends/${"0".repeat(32)}`, { key: EVA })];
    assert.deepEqual([real.status, await real.text()], [nobody.status, await nobody.text()]);
  }
  assert.deepEqual((await friends(call, ZOE)).requests, [{ id: eva, name: "Eva" }]);
  assert.equal((await call("POST", `/friends/${eva}`, { key: ZOE })).status, 200);
  assert.deepEqual((await friends(call, EVA)).friends, [{ id: zoe, name: "Zoé" }]);
  assert.deepEqual((await friends(call, ZOE)).friends, [{ id: eva, name: "Eva" }]);
  assert.deepEqual(await (await ask(call, EVA, code)).json(), { friends: true });
});

test("two people who ask each other are friends", async () => {
  const { call } = setup();
  const zoe = await codeOf(call, ZOE), eva = await codeOf(call, EVA);
  assert.equal((await ask(call, ZOE, zoe)).status, 400, "not yourself");
  assert.deepEqual(await (await ask(call, ZOE, eva)).json(), { friends: false });
  assert.deepEqual(await (await ask(call, EVA, zoe)).json(), { friends: true });
  assert.equal((await friends(call, ZOE)).friends.length, 1);
  assert.equal((await friends(call, EVA)).friends.length, 1);
});

test("a private pet is seen by its maker and friends, and by nobody else in any way", async () => {
  const { call } = setup();
  await befriend(call, ZOE, TOM);
  await ask(call, STRANGER, (await friends(call, ZOE)).code);  // asked, not accepted yet
  const reply = await (await share(call, ZOE, { visibility: "friends", creator: "Zoé" })).json();
  assert.equal(reply.private, true);
  assert.deepEqual((await catalog(call)).pets, []);
  assert.equal(await sees(call, ZOE, reply), true);
  assert.equal(await sees(call, TOM, reply), true);
  for (const key of [STRANGER, EVA, undefined, "wrong", await idOf(TOM), await idOf(ZOE)]) {
    assert.equal(await sees(call, /^.{64}$/.test(key ?? "") ? key : undefined, reply), false);
    assert.equal((await call("GET", `/sheet/${reply.id}/${reply.version}`, { key })).status, 404);
  }
  assert.equal((await call("DELETE", `/pets/${reply.id}`, { key: TOM })).status, 404);
  assert.equal((await call("DELETE", `/pets/${reply.id}`, { key: EVA })).status, 404);

  const theirs = (await friends(call, TOM)).pets[0], own = (await friends(call, ZOE)).pets[0];
  assert.equal(theirs.by, "Zoé");
  assert.ok(!("visibility" in theirs) && !("viewers" in theirs), "who else sees it is the maker's business");
  assert.equal(own.visibility, "friends");

  // someone who becomes a friend later sees it too; a declined one doesn't
  await call("DELETE", `/friends/${await idOf(STRANGER)}`, { key: ZOE });
  assert.equal(await sees(call, STRANGER, reply), false);
  await befriend(call, ZOE, EVA);
  assert.equal(await sees(call, EVA, reply), true);
  // Stop sharing
  await call("DELETE", `/pets/${reply.id}`, { key: ZOE });
  assert.equal(await sees(call, TOM, reply), false);
});

test("private answers are never kept by a cache", async () => {
  const { call } = setup();
  await befriend(call, ZOE, TOM);
  const pet = await (await share(call, ZOE, { visibility: "friends" })).json();
  for (const path of ["/friends", `/sheet/${pet.id}/${pet.version}`, `/thumb/${pet.id}/${pet.version}`]) {
    assert.equal((await call("GET", path, { key: TOM })).headers.get("cache-control"), "private, no-store", path);
  }
});

test("only the friends picked see it, and only while they are friends", async () => {
  const { call } = setup();
  await befriend(call, ZOE, TOM);
  await befriend(call, ZOE, EVA);
  const tom = await idOf(TOM), eva = await idOf(EVA), zoe = await idOf(ZOE);
  for (const visibility of [[], [await idOf(STRANGER)], [tom, await idOf(STRANGER)], [tom, 3], ["friends"], "nobody", null, {}]) {
    assert.equal((await share(call, ZOE, { visibility })).status, 400, JSON.stringify(visibility));
  }
  const pet = await (await share(call, ZOE, { visibility: [tom] })).json();
  assert.equal(await sees(call, TOM, pet), true);
  assert.equal(await sees(call, EVA, pet), false, "a friend who wasn't picked");
  assert.deepEqual((await friends(call, ZOE)).pets[0].visibility, [tom]);
  // either of them can end it, at once
  assert.equal((await call("DELETE", `/friends/${zoe}`, { key: TOM })).status, 200);
  assert.equal(await sees(call, TOM, pet), false);
  assert.deepEqual((await friends(call, ZOE)).friends.map((f) => f.id), [eva]);
  // friends again: picking them is a new choice
  await befriend(call, TOM, ZOE);
  assert.equal(await sees(call, TOM, pet), false);
  assert.equal(await sees(call, ZOE, pet), true);
});

test("removing a friend takes every private pet away from both", async () => {
  const { call } = setup();
  await befriend(call, ZOE, TOM);
  const hers = await (await share(call, ZOE, { visibility: "friends" })).json();
  const his = await (await share(call, TOM, { visibility: "friends" })).json();
  assert.ok((await sees(call, TOM, hers)) && (await sees(call, ZOE, his)));
  assert.equal((await call("DELETE", `/friends/${await idOf(TOM)}`, { key: ZOE })).status, 200);
  assert.ok(!(await sees(call, TOM, hers)) && !(await sees(call, ZOE, his)));
  assert.equal((await call("DELETE", `/friends/${await idOf(TOM)}`, { key: ZOE })).status, 404);
});

test("from everyone to friends: gone from the catalogue, the families and the old addresses", async () => {
  const { call } = setup();
  await befriend(call, ZOE, TOM);
  const open = await (await share(call, ZOE, {})).json();
  assert.equal(open.private, false);
  const other = await (await share(call, ZOE, { name: "rascal" })).json();
  const family = (key, name, pets) => post(call, key, "/families", { name, creator: "Zoé", agreed: true, pets });
  await family(ZOE, "Both", [open.id, other.id]);
  await family(STRANGER, "Only olive", [open.id]);
  const hidden = await (await share(call, ZOE, { id: open.id, visibility: "friends" })).json();
  assert.equal(hidden.id, open.id);
  const now = await catalog(call);
  assert.doesNotMatch(JSON.stringify(now), new RegExp(open.id));
  assert.deepEqual(now.families.map((f) => [f.name, f.pets]), [["Both", [other.id]]]);
  for (const kind of ["sheet", "thumb"]) {
    assert.equal((await call("GET", `/${kind}/${open.id}/${open.version}`)).status, 404);
    assert.equal((await call("GET", `/${kind}/${open.id}/${hidden.version}`)).status, 404);
  }
  // no family with a private pet in it, and the refusal is the one for a pet that is gone
  const answers = [];
  for (const [key, id] of [[ZOE, open.id], [TOM, open.id], [STRANGER, open.id], [STRANGER, "0".repeat(36)]]) {
    const refused = await family(key, "New", [other.id, id]);
    answers.push([refused.status, await refused.text()].join());
  }
  assert.equal(new Set(answers).size, 1);
  assert.match(answers[0], /^400/);
  // and back
  assert.equal((await (await share(call, ZOE, { id: open.id, visibility: "everyone" })).json()).private, false);
  assert.equal((await catalog(call)).pets.length, 2);
});

test("an old address stops at once, even while the storage still has the file", async () => {
  const { call, env } = setup();
  env.FILES.delete = async () => {};  // KV can serve a deleted file for a minute
  const open = await (await share(call, ZOE, {})).json();
  await share(call, ZOE, { visibility: "friends" });
  assert.equal((await call("GET", `/sheet/${open.id}/${open.version}`)).status, 404);
});

test("an app from before friends never makes a private pet public", async () => {
  const { call } = setup();
  await befriend(call, ZOE, TOM);
  for (const visibility of ["friends", [await idOf(TOM)]]) {
    const pet = await (await share(call, ZOE, { visibility })).json();
    for (const meta of [{ id: pet.id }, {}, { id: pet.id, name: "tom" }, { id: pet.id }]) {
      const again = await (await share(call, ZOE, meta)).json();
      assert.deepEqual([again.id, again.private], [pet.id, true]);
      assert.deepEqual((await catalog(call)).pets, []);
      assert.equal(await sees(call, TOM, again), true);
      assert.deepEqual((await friends(call, ZOE)).pets[0].visibility, visibility);
    }
  }
});

test("requests have limits: a day, waiting, and after a no", async () => {
  const { call, db } = setup();
  const later = () => db.exec("UPDATE friends SET created = created - 86400001; UPDATE creators SET code_made = code_made - 86400001");
  const zoe = await codeOf(call, ZOE), eva = await idOf(EVA);
  await ask(call, EVA, zoe);
  await ask(call, EVA, zoe);
  assert.equal((await friends(call, ZOE)).requests.length, 1, "asking twice is one request");
  await call("DELETE", `/friends/${eva}`, { key: ZOE });
  assert.equal((await ask(call, EVA, zoe)).status, 429, "a no isn't asked away the same day");
  assert.deepEqual((await friends(call, ZOE)).requests, []);
  later();
  assert.equal((await ask(call, EVA, zoe)).status, 200);
  await call("DELETE", `/friends/${eva}`, { key: ZOE });
  await codeOf(call, EVA);
  assert.equal((await ask(call, ZOE, (await friends(call, EVA)).code)).status, 200, "whoever said no can ask");

  const key = (n) => n.toString(16).padStart(64, "0");
  const codes = [];
  for (let i = 1; i <= 21; i++) codes.push(await codeOf(call, key(i)));
  for (const code of codes.slice(0, 20)) assert.equal((await ask(call, TOM, code)).status, 200);
  assert.equal((await ask(call, TOM, codes[20])).status, 429, "20 a day");
  later();
  assert.equal((await ask(call, TOM, codes[20])).status, 200);
  later();
  for (let i = 1; i <= 50; i++) assert.equal((await ask(call, key(100 + i), zoe)).status, 200);
  assert.equal((await ask(call, key(200), zoe)).status, 429, "50 waiting");
  later();
  // 100 friends
  const sofar = (await friends(call, ZOE)).friends.length;
  const insert = db.prepare("INSERT INTO friends VALUES (?, ?, ?, 'friends', 0)");
  for (let i = sofar; i < 100; i++) {
    const id = await idOf(key(1000 + i)), pair = [id, await idOf(ZOE)].sort();
    db.prepare("INSERT INTO creators (id, name) VALUES (?, 'x')").run(id);
    insert.run(...pair, id);
  }
  assert.equal((await call("POST", `/friends/${await idOf(key(101))}`, { key: ZOE })).status, 429);
  assert.equal((await ask(call, ZOE, codes[0])).status, 429);
});

test("a flood of new codes is stopped for a day; a renewed one passes", async () => {
  const { call } = setup();
  await codeOf(call, ZOE);
  for (let i = 1; i < 100; i++) await codeOf(call, i.toString(16).padStart(64, "0"));
  assert.equal((await post(call, EVA, "/friends/code", { name: "Eva" })).status, 429);
  assert.equal((await post(call, ZOE, "/friends/code", { name: "Zoé" })).status, 200);
});

test("moderation sees private pets, and removing a creator ends their friendships", async () => {
  const { call, db } = setup();
  await befriend(call, ZOE, TOM);
  await ask(call, EVA, (await friends(call, ZOE)).code);
  await share(call, ZOE, { visibility: "friends" });
  await share(call, TOM, {});
  const { creators } = await (await call("GET", "/admin/list", { key: "letmein" })).json();
  const pet = async (key) => creators.find((c) => c.name && c.pets.length && c.id === key).pets[0];
  const hers = await pet(await idOf(ZOE));
  assert.equal(hers.private, true);
  assert.equal((await pet(await idOf(TOM))).private, false);
  assert.equal((await call("GET", `/admin/files/thumb/${hers.id}/${hers.version}`, { key: "letmein" })).status, 200);
  await call("DELETE", `/admin/creators/${await idOf(ZOE)}`, { key: "letmein" });
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM friends").get().n, 0);
  assert.equal((await friends(call, ZOE)).code, null);
  assert.deepEqual((await friends(call, TOM)).friends, []);
});

test("the moderation page never reads what people typed as HTML", async () => {
  const page = await (await setup().call("GET", "/admin")).text();
  assert.doesNotMatch(page, /innerHTML|insertAdjacent|document\.write/);
});

test("a restore keeps private pets private, and brings no friendship back that ended", async () => {
  const old = setup();
  const folder = mkdtempSync(join(tmpdir(), "backup-"));
  await befriend(old.call, ZOE, TOM);
  await befriend(old.call, ZOE, EVA);
  const pet = await (await share(old.call, ZOE, { visibility: [await idOf(TOM)] })).json();
  const open = await (await share(old.call, ZOE, { name: "rascal" })).json();
  await save(as(old), folder);

  const fresh = setup();  // everything lost
  assert.deepEqual(await restore(as(fresh), folder), { creators: 3, pets: 2, families: 0, friends: 2, files: 4 });
  assert.deepEqual((await catalog(fresh.call)).pets.map((p) => p.id), [open.id]);
  assert.equal(await sees(fresh.call, TOM, pet), true);
  assert.equal(await sees(fresh.call, EVA, pet), false);
  assert.equal(await sees(fresh.call, undefined, pet), false);
  assert.equal((await friends(fresh.call, ZOE)).code, (await friends(old.call, ZOE)).code);

  // after the backup: a pet goes private, and a friend goes
  const hidden = await (await share(old.call, ZOE, { id: open.id, name: "rascal", visibility: "friends" })).json();
  await old.call("DELETE", `/friends/${await idOf(TOM)}`, { key: ZOE });
  await restore(as(old), folder);
  assert.deepEqual((await catalog(old.call)).pets, []);
  assert.equal(await sees(old.call, TOM, pet), false);
  assert.equal(await sees(old.call, TOM, hidden), false);
  assert.equal(await sees(old.call, EVA, hidden), true);
});
