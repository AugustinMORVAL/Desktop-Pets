// The marketplace: a Cloudflare Worker over D1 (who shared what) and KV (the pictures). docs/adr/0003.
// No accounts: a creator is whoever holds a key; what everyone else sees is a hash of it. What is shared is listed
// at once; /admin removes what shouldn't be there. A pet can be for its maker's friends only: then nobody else may learn
// that it exists. The app's side of this is src/market.py.
import ADMIN_PAGE from "./admin.js";

const MAX_SHEET = 2_000_000, MAX_THUMB = 200_000, MAX_BODY = 2_300_000, MAX_CONFIG = 8_000;
const MAX_NEW_A_DAY = 100;  // new pets (and families), everyone together: a flood can't fill the storage overnight
const MAX_FAMILY = 50;
const MAX_FRIENDS = 100, MAX_WAITING = 50;  // friends each, and requests waiting for one person
const MAX_ASKS_A_DAY = 20;  // friend requests one person sends
const DAY = 86_400_000;
const LISTED = 500;       // ponytail: one request lists everything; add paging when there are more pets than this
const NAME = /^[a-z0-9_]{1,40}$/;
const CODE = { letters: "23456789ABCDEFGHJKLMNPQRSTUVWXYZ", length: 10 };  // 50 bits; no 0 O 1 I
const BIO = { text: 140, character: 60, likes: 60 };  // the most characters of each; src/pet_bio.py has the same

class Fail extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

const json = (data, headers = {}) => Response.json(data, { headers });
const bearer = (request) => (request.headers.get("authorization") || "").replace(/^Bearer /, "");

async function sha256(text) {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(hash)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function creatorOf(request) {
  const key = bearer(request);
  if (!/^[0-9a-f]{64}$/.test(key)) throw new Fail(401, "Your key is missing or damaged.");
  return (await sha256(key)).slice(0, 32);
}

async function adminOnly(request, env) {
  if (!env.ADMIN_KEY || (await sha256(bearer(request))) !== (await sha256(env.ADMIN_KEY))) {
    throw new Fail(401, "Wrong admin password.");
  }
}

// ---------------------------------------------------------------- what comes in is checked here
/** U+200D where it makes one emoji of several (an astronaut): anywhere else it only disguises a name. */
const JOINED = /(?<=\p{ExtPict}[\uFE0F\p{EMod}]?)\u200d(?=\p{ExtPict})/gu;

/** A name people read: a creator's or a family's. */
function shown(value, what) {
  const text = typeof value === "string" ? value.replace(/\s+/g, " ").trim() : "";
  if (!text || text.length > 30 || /\p{C}/u.test(text.replace(JOINED, ""))) throw new Fail(400, `Give ${what} a name of 1 to 30 characters.`);
  return text;
}

function folderName(value) {
  if (typeof value !== "string" || !NAME.test(value)) throw new Fail(400, "That pet's name can't be shared.");
  return value;
}

/** pet.json's drawing settings, and nothing else from it. */
function petConfig(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) throw new Fail(400, "That pet's settings are damaged.");
  const out = {};
  for (const key of ["flip", "frames", "boxes"]) if (key in raw) out[key] = raw[key];
  const flipOk = out.flip === undefined || out.flip === "all"
    || (Array.isArray(out.flip) && out.flip.every((row) => typeof row === "string"));
  const text = JSON.stringify(out);
  if (!flipOk || text.length > MAX_CONFIG) throw new Fail(400, "That pet's settings are damaged.");
  return text;
}

/** What a pet's card says, as JSON; null when it says nothing. */
function petBio(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) throw new Fail(400, "That pet's bio is damaged.");
  const out = {};
  for (const [key, most] of Object.entries(BIO)) {
    if (raw[key] === undefined) continue;
    if (typeof raw[key] !== "string") throw new Fail(400, "That pet's bio is damaged.");
    const text = raw[key].replace(/\s+/g, " ").trim();
    if ([...text].length > most) throw new Fail(400, "That pet's bio is too long.");
    // what doesn't show can disguise the rest; U+200D joins emoji
    if (/[\p{Cc}\p{Cf}\p{Cs}\p{Co}]/u.test(text.replaceAll("\u200d", ""))) {
      throw new Fail(400, "That pet's bio has characters that can't be shared.");
    }
    if (text) out[key] = text;
  }
  return Object.keys(out).length ? JSON.stringify(out) : null;
}

async function webp(file, max, what) {
  if (!(file instanceof Blob) || file.size < 12 || file.size > max) throw new Fail(400, `${what} is missing or too big.`);
  const bytes = await file.arrayBuffer();
  const head = new TextDecoder("latin1").decode(bytes.slice(0, 12));
  if (!head.startsWith("RIFF") || head.slice(8) !== "WEBP") throw new Fail(400, `${what} must be a WebP image.`);
  return bytes;
}

// ---------------------------------------------------------------- creators
async function saveCreator(env, id, name) {
  await env.DB.prepare("INSERT INTO creators (id, name) VALUES (?, ?) ON CONFLICT (id) DO UPDATE SET name = excluded.name")
    .bind(id, name).run();
}

async function roomForMore(env, table, when = "created") {
  const row = await env.DB.prepare(`SELECT COUNT(*) AS n FROM ${table} WHERE ${when} > ?`).bind(Date.now() - DAY).first();
  if (row.n >= MAX_NEW_A_DAY) throw new Fail(429, "The marketplace is full for today. Try again tomorrow.");
}

// ---------------------------------------------------------------- friends
const pair = (x, y) => (x < y ? [x, y] : [y, x]);
const PRIVATE = { "cache-control": "private, no-store" };
/** SQL: may ?1 see the private pet p? Asked at each reading, so a friend removed is out at once. */
const ALLOWED = "(p.creator_id = ?1 OR ("
  + "EXISTS (SELECT 1 FROM json_each(p.viewers) WHERE value IN ('friends', ?1)) AND "
  + "EXISTS (SELECT 1 FROM friends WHERE a = min(p.creator_id, ?1) AND b = max(p.creator_id, ?1) AND state = 'friends')))";

async function friendsOf(env, id) {
  return (await env.DB.prepare("SELECT c.id, c.name, f.asker, f.state FROM friends f "
    + "JOIN creators c ON c.id = CASE f.a WHEN ?1 THEN f.b ELSE f.a END "
    + "WHERE (f.a = ?1 OR f.b = ?1) AND f.state <> 'gone' ORDER BY f.created DESC").bind(id).all()).results;
}

/** Everything the app shows about friends, and the private pets this person may see. */
async function friendsPage(request, env) {
  const me = await creatorOf(request);
  const known = await friendsOf(env, me);
  const names = (list) => list.map(({ id, name }) => ({ id, name }));
  const pets = (await env.DB.prepare(`SELECT ${LISTING}, p.viewers ${LISTINGS} WHERE p.viewers IS NOT NULL AND ${ALLOWED} `
    + "ORDER BY p.created DESC LIMIT ?2").bind(me, LISTED).all()).results;
  return json({
    code: (await env.DB.prepare("SELECT code FROM creators WHERE id = ?").bind(me).first())?.code ?? null,
    friends: names(known.filter((f) => f.state === "friends")),
    requests: names(known.filter((f) => f.state === "asked" && f.asker !== me)),
    // only how many: who has a code stays unsaid until they accept
    asked: known.filter((f) => f.state === "asked" && f.asker === me).length,
    // who else sees a pet is between its maker and the server
    pets: pets.map(({ viewers, ...p }) => ({ ...listing(p), ...(p.creator === me && { visibility: JSON.parse(viewers) }) })),
  }, PRIVATE);
}

/** A first code, or a new one: the old one stops working, and friends stay. */
async function newCode(request, env) {
  const me = await creatorOf(request);
  const name = shown((await request.json().catch(() => null))?.name, "yourself");
  const old = await env.DB.prepare("SELECT code FROM creators WHERE id = ?").bind(me).first();
  if (!old?.code) await roomForMore(env, "creators", "code_made");
  await saveCreator(env, me, name);
  const code = [...crypto.getRandomValues(new Uint8Array(CODE.length))].map((n) => CODE.letters[n % 32]).join("");
  await env.DB.prepare("UPDATE creators SET code = ?, code_made = COALESCE(code_made, ?) WHERE id = ?")
    .bind(code, Date.now(), me).run();
  return json({ code }, PRIVATE);
}

const friendCount = (list) => list.filter((f) => f.state === "friends").length;

async function roomForFriend(env, ...people) {
  for (const id of people) {
    if (friendCount(await friendsOf(env, id)) >= MAX_FRIENDS) {
      throw new Fail(429, `One of you already has ${MAX_FRIENDS} friends, the most there can be.`);
    }
  }
}

async function askFriend(request, env) {
  const me = await creatorOf(request);
  const body = await request.json().catch(() => null);
  const name = shown(body?.name, "yourself");
  const code = typeof body.code === "string" ? body.code.toUpperCase().replace(/[^0-9A-Z]/g, "") : "";
  const them = (await env.DB.prepare("SELECT id FROM creators WHERE code = ?").bind(code).first())?.id;
  if (!them) throw new Fail(404, "Nobody has that code. Check it with your friend.");
  if (them === me) throw new Fail(400, "That is your own code. Give it to a friend, or type theirs here.");

  const old = await env.DB.prepare("SELECT * FROM friends WHERE a = ? AND b = ?").bind(...pair(me, them)).first();
  if (old?.state === "friends") return json({ friends: true }, PRIVATE);
  if (old?.asker === me && old.state === "asked") return json({ friends: false }, PRIVATE);
  if (old?.asker === me && old.created > Date.now() - DAY) {
    throw new Fail(429, "You already asked them today. Try again tomorrow.");  // or a "no" could be asked away
  }
  if (old?.state === "asked") {
    await roomForFriend(env, me, them);
  } else {
    await roomForMore(env, "friends");
    const today = await env.DB.prepare("SELECT COUNT(*) AS n FROM friends WHERE asker = ? AND created > ?")
      .bind(me, Date.now() - DAY).first();
    if (today.n >= MAX_ASKS_A_DAY) throw new Fail(429, "That is a lot of friends for one day. Try again tomorrow.");
    if ((await friendsOf(env, me)).filter((f) => f.state === "friends" || f.asker === me).length >= MAX_FRIENDS) {
      throw new Fail(429, `You can have ${MAX_FRIENDS} friends at most.`);
    }
    if ((await friendsOf(env, them)).filter((f) => f.state === "asked" && f.asker !== them).length >= MAX_WAITING) {
      throw new Fail(429, "They have too many requests waiting. Try again later.");
    }
  }
  await saveCreator(env, me, name);
  // two people who ask each other are friends, even at the same moment
  const now = await env.DB.prepare("INSERT INTO friends (a, b, asker, state, created) VALUES (?, ?, ?, 'asked', ?) "
    + "ON CONFLICT (a, b) DO UPDATE SET "
    + "state = CASE WHEN state = 'friends' OR (state = 'asked' AND asker <> excluded.asker) THEN 'friends' ELSE 'asked' END, "
    + "asker = CASE state WHEN 'gone' THEN excluded.asker ELSE asker END, "
    + "created = CASE state WHEN 'gone' THEN excluded.created ELSE created END RETURNING state")
    .bind(...pair(me, them), me, Date.now()).first();
  return json({ friends: now.state === "friends" }, PRIVATE);
}

async function acceptFriend(env, me, them) {
  const waiting = (await friendsOf(env, me)).some((f) => f.id === them && f.state === "asked" && f.asker === them);
  if (waiting) await roomForFriend(env, me, them);
  const done = await env.DB.prepare("UPDATE friends SET state = 'friends' WHERE a = ? AND b = ? AND state = 'asked' AND asker = ?")
    .bind(...pair(me, them), them).run();
  if (!done.meta.changes) throw new Fail(404, "That request is no longer there.");
  return json({ ok: true });
}

/** Declines a request, or removes a friend. For a request you sent, the answer is the same as for nobody: it would tell
 *  whose code it was. */
async function dropFriend(env, me, them) {
  const done = await env.DB.prepare("UPDATE friends SET state = 'gone' WHERE a = ? AND b = ? "
    + "AND (state = 'friends' OR (state = 'asked' AND asker = ?))").bind(...pair(me, them), them).run();
  if (!done.meta.changes) throw new Fail(404, "That friend is no longer there.");
  for (const [maker, viewer] of [[me, them], [them, me]]) {  // friends again one day doesn't mean picked again
    await env.DB.prepare("UPDATE pets SET viewers = (SELECT json_group_array(value) FROM json_each(viewers) WHERE value <> ?) "
      + "WHERE creator_id = ? AND viewers LIKE '[%'").bind(viewer, maker).run();
  }
  return json({ ok: true });
}

/** pets.viewers for what the app asked; undefined when it said nothing, as apps from before friends do. */
async function petViewers(env, maker, visibility) {
  if (visibility === undefined) return undefined;
  if (visibility === "everyone") return null;
  if (visibility === "friends") return JSON.stringify("friends");
  if (!Array.isArray(visibility) || !visibility.length || visibility.length > MAX_FRIENDS) {
    throw new Fail(400, "Choose who can see that pet.");
  }
  const friends = new Set((await friendsOf(env, maker)).filter((f) => f.state === "friends").map((f) => f.id));
  if (!visibility.every((id) => friends.has(id))) throw new Fail(400, "Someone you picked isn't your friend any more.");
  return JSON.stringify([...new Set(visibility)]);
}

// ---------------------------------------------------------------- pets and families
const dropFiles = (env, id, version) =>
  Promise.all([env.FILES.delete(`sheet/${id}/${version}`), env.FILES.delete(`thumb/${id}/${version}`)]);

async function sharePet(request, env) {
  const creator = await creatorOf(request);
  const length = Number(request.headers.get("content-length"));
  if (!length || length > MAX_BODY) throw new Fail(413, "That pet is too big to share.");
  let form, meta;
  try {
    form = await request.formData();
    meta = JSON.parse(form.get("meta"));
  } catch {
    throw new Fail(400, "That upload is damaged.");
  }
  if (meta?.agreed !== true) throw new Fail(400, "Confirm that you made it and anyone may use it.");
  const name = folderName(meta.name), species = folderName(meta.species || meta.name);
  const maker = shown(meta.creator, "yourself");
  const config = petConfig(meta.config);
  let bio = meta.bio === undefined ? undefined : petBio(meta.bio);
  const viewers = await petViewers(env, creator, meta.visibility);
  const sheet = await webp(form.get("sheet"), MAX_SHEET, "The sprite sheet");
  const thumb = await webp(form.get("thumb"), MAX_THUMB, "The preview");

  // the listing this updates: the one the app remembers (it survives a rename), else the one with this name
  const find = (column, value) =>
    env.DB.prepare(`SELECT id, name, version, bio, viewers FROM pets WHERE creator_id = ? AND ${column} = ?`).bind(creator, value).first();
  const old = (typeof meta.id === "string" && (await find("id", meta.id))) || (await find("name", name));
  if (old && old.name !== name && (await find("name", name))) {
    throw new Fail(409, "You already share another pet with that name.");
  }
  if (!old) await roomForMore(env, "pets");
  if (bio === undefined) bio = old?.bio ?? null;  // an app from before bios: it can't mean to erase this one
  await saveCreator(env, creator, maker);

  const id = old?.id ?? crypto.randomUUID();
  const version = crypto.randomUUID().slice(0, 8);  // new files each time, so no stale copy is ever served
  await env.FILES.put(`sheet/${id}/${version}`, sheet);
  await env.FILES.put(`thumb/${id}/${version}`, thumb);
  if (old) {
    // unsaid, who sees it isn't written at all: an old app must not undo what another one changes meanwhile
    const seen = viewers === undefined ? [] : [viewers];
    await env.DB.prepare(`UPDATE pets SET name = ?, species = ?, config = ?, version = ?, bio = ?${seen.length ? ", viewers = ?" : ""} WHERE id = ?`)
      .bind(name, species, config, version, bio, ...seen, id).run();
    await dropFiles(env, id, old.version);
  } else {
    await env.DB.prepare("INSERT INTO pets (id, creator_id, name, species, config, version, created, bio, viewers) "
      + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)")
      .bind(id, creator, name, species, config, version, Date.now(), bio, viewers ?? null).run();
  }
  return json({ id, version, private: (viewers === undefined ? old?.viewers ?? null : viewers) !== null });
}

async function shareFamily(request, env) {
  const creator = await creatorOf(request);
  const body = await request.json().catch(() => null);
  if (body?.agreed !== true) throw new Fail(400, "Confirm that you made it and anyone may use it.");
  const name = shown(body.name, "your family"), maker = shown(body.creator, "yourself");
  const pets = Array.isArray(body.pets) ? [...new Set(body.pets.filter((p) => typeof p === "string"))] : [];
  if (!pets.length || pets.length > MAX_FAMILY) throw new Fail(400, `A family holds 1 to ${MAX_FAMILY} pets.`);
  const known = await env.DB.prepare(`SELECT COUNT(*) AS n FROM pets WHERE viewers IS NULL AND id IN (${pets.map(() => "?")})`)
    .bind(...pets).first();
  if (known.n !== pets.length) throw new Fail(400, "Some of those pets are no longer shared.");
  const old = await env.DB.prepare("SELECT id FROM families WHERE creator_id = ? AND name = ?").bind(creator, name).first();
  if (!old) await roomForMore(env, "families");
  await saveCreator(env, creator, maker);
  const id = old?.id ?? crypto.randomUUID();
  await env.DB.prepare("INSERT INTO families (id, creator_id, name, pets, created) VALUES (?, ?, ?, ?, ?) "
    + "ON CONFLICT (creator_id, name) DO UPDATE SET pets = excluded.pets")
    .bind(id, creator, name, JSON.stringify(pets), Date.now()).run();
  return json({ id });
}

async function removePet(env, id, creator) {
  const row = await env.DB.prepare("SELECT creator_id, version FROM pets WHERE id = ?").bind(id).first();
  if (!row || (creator && row.creator_id !== creator)) throw new Fail(404, "That pet isn't shared.");
  await env.DB.prepare("DELETE FROM pets WHERE id = ?").bind(id).run();
  await dropFiles(env, id, row.version);
  return json({ ok: true });
}

async function removeFamily(env, id, creator) {
  const done = await env.DB.prepare("DELETE FROM families WHERE id = ? AND creator_id = ?").bind(id, creator).run();
  if (!done.meta.changes) throw new Fail(404, "That family isn't shared.");
  return json({ ok: true });
}

// ---------------------------------------------------------------- reading
const LISTING = "p.id, p.name, p.species, p.config, p.version, p.downloads, p.bio, c.id AS creator, c.name AS maker";
const LISTINGS = "FROM pets p JOIN creators c ON c.id = p.creator_id";
const listing = ({ maker, config, bio, ...p }) => ({ ...p, by: maker, config: JSON.parse(config), bio: JSON.parse(bio ?? "{}") });

async function catalog(env) {
  const pets = (await env.DB.prepare(`SELECT ${LISTING} ${LISTINGS} WHERE p.viewers IS NULL ORDER BY p.created DESC LIMIT ?`)
    .bind(LISTED).all()).results;
  const families = (await env.DB.prepare(
    "SELECT f.id, f.name, f.pets, c.id AS creator, c.name AS maker FROM families f JOIN creators c ON c.id = f.creator_id "
    + "ORDER BY f.created DESC LIMIT ?").bind(LISTED).all()).results;
  const listed = new Set(pets.map((p) => p.id));
  return json({
    pets: pets.map(listing),
    families: families.map(({ maker, pets, ...f }) => ({ ...f, by: maker, pets: JSON.parse(pets).filter((id) => listed.has(id)) }))
      .filter((f) => f.pets.length),
  }, { "cache-control": "max-age=60" });
}

/** `look`: someone is only looking at what the pet does, which isn't a download. */
async function picture(request, env, ctx, kind, id, version) {
  const look = new URL(request.url).searchParams.get("look") === "1";
  const me = await creatorOf(request).catch(() => "");  // without a key too, a private pet is only "no longer shared"
  // the version is checked here, not left to KV: a deleted file can live on for a minute in its cache
  const pet = await env.DB.prepare(`SELECT p.viewers FROM pets p WHERE p.id = ?2 AND p.version = ?3 AND (p.viewers IS NULL OR ${ALLOWED})`)
    .bind(me, id, version).first();
  const bytes = pet && await env.FILES.get(`${kind}/${id}/${version}`, "arrayBuffer");
  if (!bytes) throw new Fail(404, "That pet is no longer shared.");
  if (kind === "sheet" && !look) {
    ctx.waitUntil(env.DB.prepare("UPDATE pets SET downloads = downloads + 1 WHERE id = ?").bind(id).run());
  }
  return new Response(bytes, { headers: {
    "content-type": "image/webp", "x-content-type-options": "nosniff", ...(pet.viewers !== null && PRIVATE) } });
}

// ---------------------------------------------------------------- moderation (/admin)
async function everything(env) {
  // whoever shared last comes first: that is what is left to look at
  const creators = (await env.DB.prepare("SELECT c.id, c.name FROM creators c LEFT JOIN pets p ON p.creator_id = c.id "
    + "GROUP BY c.id ORDER BY MAX(p.created) DESC").all()).results;
  const pets = (await env.DB.prepare("SELECT id, creator_id, name, version, downloads, bio, viewers FROM pets ORDER BY created DESC")
    .all()).results;
  const families = (await env.DB.prepare("SELECT creator_id, name FROM families ORDER BY name").all()).results;
  return json({
    creators: creators.map((c) => ({
      ...c,
      pets: pets.filter((p) => p.creator_id === c.id)
        .map(({ viewers, ...p }) => ({ ...p, bio: JSON.parse(p.bio ?? "{}"), private: viewers !== null })),
      families: families.filter((f) => f.creator_id === c.id).map((f) => f.name),
    })),
  });
}

async function removeCreator(env, id) {
  const pets = (await env.DB.prepare("SELECT id, version FROM pets WHERE creator_id = ?").bind(id).all()).results;
  for (const p of pets) await dropFiles(env, p.id, p.version);
  for (const table of ["pets", "families"]) await env.DB.prepare(`DELETE FROM ${table} WHERE creator_id = ?`).bind(id).run();
  await env.DB.prepare("DELETE FROM friends WHERE a = ?1 OR b = ?1").bind(id).run();
  await env.DB.prepare("DELETE FROM creators WHERE id = ?").bind(id).run();
  return json({ ok: true });
}

// ---------------------------------------------------------------- backup and restore (backup.js)
const TABLES = {  // a column added by a migration goes here too, or backups leave it out (test.js checks)
  creators: ["id", "name", "approved", "code", "code_made"],  // approved: no longer read; kept so no data is dropped
  pets: ["id", "creator_id", "name", "species", "config", "version", "downloads", "created", "bio", "viewers"],
  families: ["id", "creator_id", "name", "pets", "created"],
  friends: ["a", "b", "asker", "state", "created"],
};

async function exportRows(env) {
  const out = {};
  for (const [table, columns] of Object.entries(TABLES)) {
    out[table] = (await env.DB.prepare(`SELECT ${columns} FROM ${table}`).all()).results;
  }
  return json(out);
}

/** Adds back rows that are missing; what is there now is never overwritten. */
async function importRows(request, env) {
  const { table, rows } = (await request.json().catch(() => null)) ?? {};
  if (!Object.hasOwn(TABLES, table) || !Array.isArray(rows) || rows.length > 40) {
    throw new Fail(400, "That backup is damaged.");
  }
  const columns = TABLES[table];
  let added = 0;
  for (const row of rows) {
    const done = await env.DB.prepare(`INSERT OR IGNORE INTO ${table} (${columns}) VALUES (${columns.map(() => "?")})`)
      .bind(...columns.map((c) => row[c] ?? null)).run();
    added += done.meta.changes;
  }
  return json({ added });
}

async function readFile(env, kind, id, version) {
  const bytes = await env.FILES.get(`${kind}/${id}/${version}`, "arrayBuffer");  // not counted as a download
  if (!bytes) throw new Fail(404, "No such file.");
  return new Response(bytes, { headers: { "content-type": "image/webp" } });
}

async function writeFile(request, env, kind, id, version) {
  const key = `${kind}/${id}/${version}`;
  if (await env.FILES.get(key, "arrayBuffer")) return json({ written: false });
  const bytes = await webp(await request.blob(), kind === "sheet" ? MAX_SHEET : MAX_THUMB, "That file");
  await env.FILES.put(key, bytes);
  return json({ written: true });
}

// ---------------------------------------------------------------- routes
const UUID = "([0-9a-f-]{36})", HASH = "([0-9a-f]{32})";
const FILE = `(sheet|thumb)/${UUID}/([0-9a-f]{8})`;
const ROUTES = [
  ["GET", "/catalog", (rq, env) => catalog(env)],
  ["GET", `/${FILE}`, (rq, env, ctx, kind, id, v) => picture(rq, env, ctx, kind, id, v)],
  ["GET", "/friends", (rq, env) => friendsPage(rq, env)],
  ["POST", "/friends", (rq, env) => askFriend(rq, env)],
  ["POST", "/friends/code", (rq, env) => newCode(rq, env)],
  ["POST", `/friends/${HASH}`, async (rq, env, ctx, id) => acceptFriend(env, await creatorOf(rq), id)],
  ["DELETE", `/friends/${HASH}`, async (rq, env, ctx, id) => dropFriend(env, await creatorOf(rq), id)],
  ["POST", "/pets", (rq, env) => sharePet(rq, env)],
  ["POST", "/families", (rq, env) => shareFamily(rq, env)],
  ["DELETE", `/pets/${UUID}`, async (rq, env, ctx, id) => removePet(env, id, await creatorOf(rq))],
  ["DELETE", `/families/${UUID}`, async (rq, env, ctx, id) => removeFamily(env, id, await creatorOf(rq))],
  ["GET", "/admin", () => new Response(ADMIN_PAGE, {
    headers: {
      "content-type": "text/html; charset=utf-8",
      "content-security-policy": "default-src 'self'; img-src 'self' blob:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'",
    },
  })],
  ["GET", "/admin/list", async (rq, env) => (await adminOnly(rq, env), everything(env))],
  ["DELETE", `/admin/creators/${HASH}`, async (rq, env, ctx, id) => (await adminOnly(rq, env), removeCreator(env, id))],
  ["DELETE", `/admin/pets/${UUID}`, async (rq, env, ctx, id) => (await adminOnly(rq, env), removePet(env, id))],
  ["GET", "/admin/export", async (rq, env) => (await adminOnly(rq, env), exportRows(env))],
  ["POST", "/admin/import", async (rq, env) => (await adminOnly(rq, env), importRows(rq, env))],
  ["GET", `/admin/files/${FILE}`, async (rq, env, ctx, kind, id, v) => (await adminOnly(rq, env), readFile(env, kind, id, v))],
  ["PUT", `/admin/files/${FILE}`, async (rq, env, ctx, kind, id, v) => (await adminOnly(rq, env), writeFile(rq, env, kind, id, v))],
].map(([method, path, run]) => [method, new RegExp(`^${path}$`), run]);

export default {
  async fetch(request, env, ctx) {
    const { pathname } = new URL(request.url);
    try {
      for (const [method, path, run] of ROUTES) {
        const match = request.method === method && path.exec(pathname);
        if (match) return await run(request, env, ctx, ...match.slice(1));
      }
      throw new Fail(404, "Nothing here.");
    } catch (e) {
      if (!(e instanceof Fail)) console.error(e);
      return Response.json({ error: e instanceof Fail ? e.message : "The marketplace had a problem. Try again later." },
        { status: e instanceof Fail ? e.status : 500 });
    }
  },
};
