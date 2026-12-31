// The real marketplace server (server/worker.js) on this computer, for the end-to-end tests: real SQL in memory, a Map for
// the pictures, as in server/test.js. Prints its address; stops when whoever started it does (stdin closes).
import { readFileSync, readdirSync } from "node:fs";
import { createServer } from "node:http";
import { DatabaseSync } from "node:sqlite";

import worker from "../../server/worker.js";

const db = new DatabaseSync(":memory:");
const migrations = new URL("../../server/migrations/", import.meta.url);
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

const server = createServer(async (req, res) => {
  const parts = [];
  for await (const part of req) parts.push(part);
  const request = new Request(`http://market.test${req.url}`,
    { method: req.method, headers: req.headers, ...(parts.length && { body: Buffer.concat(parts) }) });
  const response = await worker.fetch(request, env, { waitUntil: () => {} });
  res.writeHead(response.status, Object.fromEntries(response.headers));
  res.end(Buffer.from(await response.arrayBuffer()));
});
server.listen(0, "127.0.0.1", () => console.log(`http://127.0.0.1:${server.address().port}`));
process.stdin.resume().on("end", () => process.exit());
