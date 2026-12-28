---
name: marketplace
description: Run the Desktop Pets marketplace server (server/): remove shared pets, deploy, back up, restore, and change the database with a migration. Use when asked about the marketplace's data, moderation, a backup or restore, a database or schema change, a deploy, or why sharing or browsing fails.
---

# Run the marketplace

The server is a Cloudflare Worker in `server/`, with D1 for the records and KV for the pictures
(`docs/adr/0003`). The app's side is `src/market.py` and `src/market_page.py`; the server's address is `URL` in
`src/market.py`. The maintainer's own guide is `server/README.md`: keep this skill and it in agreement.

Run every command from `server/`. The moderation password is in `~/.desktop-pets-market-password`: scripts read
it from there. Never print it, or put it in a chat, a commit or a command line that gets logged.

## Moderate

Nothing is approved first: what people share is listed at once. `<URL>/admin` shows it, newest first. **Remove**
and **Remove creator** delete for good, pictures included, so back up first when in doubt. Deleting is the
maintainer's decision: ask before doing it.

## Back up and restore

```bash
node backup.js save                 # into ~/DesktopPets-backups/<date>/
node backup.js restore <folder>
```

- Restore adds back what is missing and never overwrites. To undo a bad update, remove that pet on `/admin`, then
  restore.
- A backup holds other people's pets: keep it out of the repository, which is public.
- A large restore can pass the free plan's 1,000 writes a day: run it again the next day, it carries on.
- The records alone can also be rolled back with `npx wrangler d1 time-travel restore desktop-pets-market
  --timestamp=...` (the last 7 days on the free plan). It overwrites everything since, and brings back no pictures:
  ask before running it.

## Change the database

1. `npx wrangler d1 migrations create DB <what_changes>` adds a numbered file in `migrations/`.
2. Write the SQL in it. Only add: released apps talk to this server, so never rename or drop what `/catalog`
   returns. Never edit a migration that has been applied; add another.
3. Put a new column in `TABLES` in `worker.js` too, or backups leave it out (`test.js` checks). A new table goes in
   `backup.js` too.
4. `node --test test.js`, then `npx wrangler d1 migrations apply DB --local` to try it.
5. Back up, then deploy. Deploying applies what isn't applied yet, before the new code goes live.

## Deploy

A merge to `main` deploys when the three repository secrets are set (`server/README.md`). Otherwise, from a
logged-in computer (`npx wrangler login`), on an up-to-date `main`:

```bash
ADMIN_KEY="$(cat ~/.desktop-pets-market-password)" node deploy.js
```

Then check `<URL>/catalog` answers. Never deploy a version from before `0003_friends.sql` again: it would list
private pets to everyone.

## Try things safely

```bash
npx wrangler d1 migrations apply DB --local
npx wrangler dev --var ADMIN_KEY:local-test-password
PETS_MARKET_URL=http://localhost:8787 python ../src/pets.py
MARKET_URL=http://localhost:8787 ADMIN_KEY=local-test-password node backup.js save /tmp/market-backup
```
