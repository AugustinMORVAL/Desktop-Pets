// The marketplace: a Cloudflare Worker over D1 (who shared what) and KV (the pictures). docs/adr/0003.
// No accounts: a creator is whoever holds a key; what everyone else sees is a hash of it. What is shared is listed
// at once; /admin removes what shouldn't be there. The app's side of this is src/market.py.
import ADMIN_PAGE from "./admin.js";

const MAX_SHEET = 2_000_000, MAX_THUMB = 200_000, MAX_BODY = 2_300_000, MAX_CONFIG = 8_000;
const MAX_NEW_A_DAY = 100;  // new pets (and families), everyone together: a flood can't fill the storage overnight
const MAX_FAMILY = 50;
const LISTED = 500;       // ponytail: one request lists everything; add paging when there are more pets than this
const NAME = /^[a-z0-9_]{1,40}$/;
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
/** A name people read: a creator's or a family's. */
function shown(value, what) {
  const text = typeof value === "string" ? value.replace(/\s+/g, " ").trim() : "";
  if (!text || text.length > 30 || /\p{C}/u.test(text)) throw new Fail(400, `Give ${what} a name of 1 to 30 characters.`);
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

async function roomForMore(env, table) {
  const row = await env.DB.prepare(`SELECT COUNT(*) AS n FROM ${table} WHERE created > ?`).bind(Date.now() - 86_400_000).first();
  if (row.n >= MAX_NEW_A_DAY) throw new Fail(429, "The marketplace is full for today. Try again tomorrow.");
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
  const sheet = await webp(form.get("sheet"), MAX_SHEET, "The sprite sheet");
  const thumb = await webp(form.get("thumb"), MAX_THUMB, "The preview");

  // the listing this updates: the one the app remembers (it survives a rename), else the one with this name
  const find = (column, value) =>
    env.DB.prepare(`SELECT id, name, version, bio FROM pets WHERE creator_id = ? AND ${column} = ?`).bind(creator, value).first();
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
    await env.DB.prepare("UPDATE pets SET name = ?, species = ?, config = ?, version = ?, bio = ? WHERE id = ?")
      .bind(name, species, config, version, bio, id).run();
    await dropFiles(env, id, old.version);
  } else {
    await env.DB.prepare("INSERT INTO pets (id, creator_id, name, species, config, version, created, bio) "
      + "VALUES (?, ?, ?, ?, ?, ?, ?, ?)")
      .bind(id, creator, name, species, config, version, Date.now(), bio).run();
  }
  return json({ id, version });
}

async function shareFamily(request, env) {
  const creator = await creatorOf(request);
  const body = await request.json().catch(() => null);
  if (body?.agreed !== true) throw new Fail(400, "Confirm that you made it and anyone may use it.");
  const name = shown(body.name, "your family"), maker = shown(body.creator, "yourself");
  const pets = Array.isArray(body.pets) ? [...new Set(body.pets.filter((p) => typeof p === "string"))] : [];
  if (!pets.length || pets.length > MAX_FAMILY) throw new Fail(400, `A family holds 1 to ${MAX_FAMILY} pets.`);
  const known = await env.DB.prepare(`SELECT COUNT(*) AS n FROM pets WHERE id IN (${pets.map(() => "?")})`)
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
async function catalog(env) {
  const pets = (await env.DB.prepare(
    "SELECT p.id, p.name, p.species, p.config, p.version, p.downloads, p.bio, c.id AS creator, c.name AS maker "
    + "FROM pets p JOIN creators c ON c.id = p.creator_id ORDER BY p.created DESC LIMIT ?")
    .bind(LISTED).all()).results;
  const families = (await env.DB.prepare(
    "SELECT f.id, f.name, f.pets, c.id AS creator, c.name AS maker FROM families f JOIN creators c ON c.id = f.creator_id "
    + "ORDER BY f.created DESC LIMIT ?").bind(LISTED).all()).results;
  const listed = new Set(pets.map((p) => p.id));
  return json({
    pets: pets.map(({ maker, config, bio, ...p }) => ({ ...p, by: maker, config: JSON.parse(config), bio: JSON.parse(bio ?? "{}") })),
    families: families.map(({ maker, pets, ...f }) => ({ ...f, by: maker, pets: JSON.parse(pets).filter((id) => listed.has(id)) }))
      .filter((f) => f.pets.length),
  }, { "cache-control": "max-age=60" });
}

/** `look`: someone is only looking at what the pet does, which isn't a download. */
async function picture(env, ctx, kind, id, version, look) {
  const bytes = await env.FILES.get(`${kind}/${id}/${version}`, "arrayBuffer");
  if (!bytes) throw new Fail(404, "That pet is no longer shared.");
  if (kind === "sheet" && !look) {
    ctx.waitUntil(env.DB.prepare("UPDATE pets SET downloads = downloads + 1 WHERE id = ?").bind(id).run());
  }
  return new Response(bytes, { headers: { "content-type": "image/webp", "x-content-type-options": "nosniff" } });
}

// ---------------------------------------------------------------- moderation (/admin)
async function everything(env) {
  // whoever shared last comes first: that is what is left to look at
  const creators = (await env.DB.prepare("SELECT c.id, c.name FROM creators c LEFT JOIN pets p ON p.creator_id = c.id "
    + "GROUP BY c.id ORDER BY MAX(p.created) DESC").all()).results;
  const pets = (await env.DB.prepare("SELECT id, creator_id, name, version, downloads, bio FROM pets ORDER BY created DESC")
    .all()).results;
  const families = (await env.DB.prepare("SELECT creator_id, name FROM families ORDER BY name").all()).results;
  return json({
    creators: creators.map((c) => ({
      ...c,
      pets: pets.filter((p) => p.creator_id === c.id).map((p) => ({ ...p, bio: JSON.parse(p.bio ?? "{}") })),
      families: families.filter((f) => f.creator_id === c.id).map((f) => f.name),
    })),
  });
}

async function removeCreator(env, id) {
  const pets = (await env.DB.prepare("SELECT id, version FROM pets WHERE creator_id = ?").bind(id).all()).results;
  for (const p of pets) await dropFiles(env, p.id, p.version);
  for (const table of ["pets", "families"]) await env.DB.prepare(`DELETE FROM ${table} WHERE creator_id = ?`).bind(id).run();
  await env.DB.prepare("DELETE FROM creators WHERE id = ?").bind(id).run();
  return json({ ok: true });
}

// ---------------------------------------------------------------- backup and restore (backup.js)
const TABLES = {  // a column added by a migration goes here too, or backups leave it out (test.js checks)
  creators: ["id", "name", "approved"],  // approved: no longer read; kept so no data is dropped
  pets: ["id", "creator_id", "name", "species", "config", "version", "downloads", "created", "bio"],
  families: ["id", "creator_id", "name", "pets", "created"],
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
  ["GET", `/${FILE}`, (rq, env, ctx, kind, id, v) =>
    picture(env, ctx, kind, id, v, new URL(rq.url).searchParams.get("look") === "1")],
  ["POST", "/pets", (rq, env) => sharePet(rq, env)],
  ["POST", "/families", (rq, env) => shareFamily(rq, env)],
  ["DELETE", `/pets/${UUID}`, async (rq, env, ctx, id) => removePet(env, id, await creatorOf(rq))],
  ["DELETE", `/families/${UUID}`, async (rq, env, ctx, id) => removeFamily(env, id, await creatorOf(rq))],
  ["GET", "/admin", () => new Response(ADMIN_PAGE, {
    headers: {
      "content-type": "text/html; charset=utf-8",
      "content-security-policy": "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'",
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
