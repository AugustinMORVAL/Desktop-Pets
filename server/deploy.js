// node server/deploy.js puts the marketplace online; .github/workflows/market.yml runs it on every merge to main.
// The database and the storage are found by name (made the first time), so a redeploy never starts an empty one.
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const NAME = "desktop-pets-market";
const HERE = dirname(fileURLToPath(import.meta.url));
const CONFIG = "wrangler.deploy.toml";  // wrangler.toml plus the ids: made here, never committed

function findOrCreate(wrangler, list, create, nameKey, idKey) {
  const look = () => {
    const out = wrangler(list);
    return JSON.parse(out.slice(out.search(/^\[/m))).find((x) => x[nameKey] === NAME)?.[idKey];
  };
  let found = look();
  if (!found) {
    wrangler(create);
    found = look();
  }
  if (!found) throw new Error(`Couldn't find or create it: wrangler ${create.join(" ")}`);
  return found;
}

/** Deploys with `wrangler(args, input)`, which returns what the command printed. Returns the server's address. */
export function deploy(wrangler, adminKey, here = HERE) {
  if (!adminKey || adminKey.length < 12) {
    throw new Error("Choose a moderation password of at least 12 characters (MARKET_ADMIN_KEY).");
  }
  const db = findOrCreate(wrangler, ["d1", "list", "--json"], ["d1", "create", NAME, "--location", "weur"],
    "name", "uuid");
  const kv = findOrCreate(wrangler, ["kv", "namespace", "list"], ["kv", "namespace", "create", NAME], "title", "id");
  const config = readFileSync(join(here, "wrangler.toml"), "utf8")
    .replace('binding = "DB"', `binding = "DB"\ndatabase_name = "${NAME}"\ndatabase_id = "${db}"`)
    .replace('binding = "FILES"', `binding = "FILES"\nid = "${kv}"`);
  writeFileSync(join(here, CONFIG), config);
  wrangler(["d1", "migrations", "apply", "DB", "--remote", "-c", CONFIG]);  // migrations/ not applied yet
  const out = wrangler(["deploy", "-c", CONFIG]);
  const url = out.match(new RegExp(`https://${NAME}\\.[\\w-]+\\.workers\\.dev`))?.[0];
  if (!url) {
    throw new Error("No address was printed. Choose your workers.dev subdomain in the Cloudflare dashboard "
      + "(Workers & Pages), then run this again.");
  }
  wrangler(["secret", "put", "ADMIN_KEY", "-c", CONFIG], adminKey);
  return url;
}

function main() {
  const { CI, CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID, ADMIN_KEY } = process.env;
  if (CI && !(CLOUDFLARE_API_TOKEN && CLOUDFLARE_ACCOUNT_ID && ADMIN_KEY)) {
    console.log("::warning::Nothing was deployed: the marketplace's three secrets aren't all set. "
      + "Add them (server/README.md), then run this workflow again.");
    return;
  }
  const wrangler = (args, input) => {
    const out = execFileSync("npx", ["--yes", "wrangler@4.177.0", ...args], {
      cwd: HERE, encoding: "utf8", input,
      stdio: [input === undefined ? "ignore" : "pipe", "pipe", "inherit"],
      env: { ...process.env, WRANGLER_SEND_METRICS: "false", WRANGLER_HIDE_BANNER: "true" },
    });
    process.stdout.write(out);
    return out;
  };
  const url = deploy(wrangler, ADMIN_KEY);
  const app = join(HERE, "..", "src", "market.py");  // the app learns where it is
  writeFileSync(app, readFileSync(app, "utf8").replace(/^URL = "[^"]*"/m, `URL = "${url}"`));
  console.log(`\nThe marketplace is at ${url} (moderate it at ${url}/admin).`);
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) main();
