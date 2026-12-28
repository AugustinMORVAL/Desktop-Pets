// node backup.js save [folder]      every record and picture, into a dated folder outside the repository
// node backup.js restore <folder>   adds back what is missing; what is on the server now is never overwritten
// The password: ADMIN_KEY, else ~/.desktop-pets-market-password. The address: MARKET_URL, else src/market.py's.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const TABLES = ["creators", "pets", "families", "friends"];
const KINDS = ["sheet", "thumb"];
const CHUNK = 40;  // rows per request: the free plan allows 50 database queries in one

async function ok(response) {
  if (!response.ok) {
    const { error } = await response.json().catch(() => ({}));
    throw new Error(`The server answered ${response.status}: ${error ?? "no reason given"}`);
  }
  return response;
}

const records = async (call) => (await ok(await call("GET", "/admin/export"))).json();

/** `call(method, path, body)` returns the server's Response. */
export async function save(call, folder) {
  const data = await records(call);
  for (const kind of KINDS) mkdirSync(join(folder, kind), { recursive: true });
  let files = 0, missing = 0;
  for (const pet of data.pets) {
    for (const kind of KINDS) {
      const response = await call("GET", `/admin/files/${kind}/${pet.id}/${pet.version}`);
      if (response.status === 404) {
        missing++;
        continue;
      }
      writeFileSync(join(folder, kind, `${pet.id}-${pet.version}.webp`), Buffer.from(await (await ok(response)).arrayBuffer()));
      files++;
    }
  }
  writeFileSync(join(folder, "records.json"), JSON.stringify(data, null, 2));  // last: it marks a complete backup
  return { creators: data.creators.length, pets: data.pets.length, families: data.families.length,
           friends: data.friends?.length ?? 0, files, missing };
}

export async function restore(call, folder) {
  const data = JSON.parse(readFileSync(join(folder, "records.json"), "utf8"));
  const added = {};
  for (const table of TABLES) {
    added[table] = 0;
    const rows = data[table] ?? [];  // a backup from before that table
    for (let i = 0; i < rows.length; i += CHUNK) {
      const body = JSON.stringify({ table, rows: rows.slice(i, i + CHUNK) });
      added[table] += (await (await ok(await call("POST", "/admin/import", body))).json()).added;
    }
  }
  let files = 0;
  for (const pet of (await records(call)).pets) {  // only the pictures today's records point at
    for (const kind of KINDS) {
      const path = join(folder, kind, `${pet.id}-${pet.version}.webp`);
      if (!existsSync(path)) continue;
      const response = await ok(await call("PUT", `/admin/files/${kind}/${pet.id}/${pet.version}`, readFileSync(path)));
      if ((await response.json()).written) files++;
    }
  }
  return { ...added, files };
}

async function main([command, folder]) {
  if (command !== "save" && !(command === "restore" && folder)) {
    throw new Error("Use: node backup.js save [folder]  |  node backup.js restore <folder>");
  }
  const saved = join(homedir(), ".desktop-pets-market-password");
  const password = process.env.ADMIN_KEY || (existsSync(saved) && readFileSync(saved, "utf8").trim());
  if (!password) throw new Error(`Set ADMIN_KEY, or put the moderation password in ${saved}`);
  const app = join(dirname(fileURLToPath(import.meta.url)), "..", "src", "market.py");
  const url = process.env.MARKET_URL || readFileSync(app, "utf8").match(/^URL = "([^"]+)"/m)?.[1];
  if (!url) throw new Error("No server address: deploy first, or set MARKET_URL.");
  const call = (method, path, body) =>
    fetch(url + path, { method, body, headers: { authorization: `Bearer ${password}`, "user-agent": "DesktopPets-backup" } });

  if (command === "save") {
    folder ??= join(homedir(), "DesktopPets-backups", new Date().toISOString().slice(0, 19).replace(/[T:]/g, "-"));
    console.log(await save(call, folder));
    console.log(`Saved to ${folder}`);
  } else {
    console.log("Added back:", await restore(call, folder));
  }
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  main(process.argv.slice(2)).catch((e) => {
    console.error(e.message);
    process.exit(1);
  });
}
