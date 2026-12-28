# The marketplace server

A Cloudflare Worker that stores what people share: D1 for who shared what, KV for the pictures
([why](../docs/adr/0003-marketplace-on-cloudflare.md)). A pet can be for everyone, or only for its maker's friends
([how](../docs/adr/0004-friends-without-accounts.md)). It fits the free plan.

## Put it online (once, about 10 minutes)

A merge to `main` that changes `server/` deploys it ([market.yml](../.github/workflows/market.yml)). Do this first:

1. Make a free [Cloudflare account](https://dash.cloudflare.com/sign-up), then open **Workers & Pages** once and
   choose your `workers.dev` subdomain.
2. Create an [API token](https://dash.cloudflare.com/profile/api-tokens) from the **Edit Cloudflare Workers**
   template, and add the **D1: Edit** permission to it.
3. Add three repository secrets (GitHub: **Settings → Secrets and variables → Actions**):

   | Secret | What it is |
   |---|---|
   | `CLOUDFLARE_API_TOKEN` | the token from step 2 |
   | `CLOUDFLARE_ACCOUNT_ID` | the account ID, on the Workers & Pages overview |
   | `MARKET_ADMIN_KEY` | your moderation password, 12 characters or more; make it long |

4. Merge. If the change is already merged: **Actions → Marketplace → Run workflow**.

The first run creates the database and the storage, and commits the server's address into `URL` in
[`src/market.py`](../src/market.py). Installed apps get the marketplace with the next
[release](../docs/RELEASING.md). While `URL` is empty, the app has no marketplace.

From your own computer instead: `npx wrangler login`, then `ADMIN_KEY='your password' node deploy.js`.

## Moderate

What people share is listed at once: nobody approves it first. Open `<address>/admin` and type the password to
see it, newest first. **Remove** and **Remove creator** delete for good; a removed creator can still share again.
Pets shared with friends only are there too, marked **Private**.

## Back up and restore

```bash
node backup.js save                 # every record and picture, into ~/DesktopPets-backups/<date>/
node backup.js restore <folder>     # adds back what is missing; never overwrites
```

Both use the password in `~/.desktop-pets-market-password` (or `ADMIN_KEY`). Keep backups out of this repository:
they hold private pets, who is friends with whom, and friend codes. A pet that is gone comes back as it was that day, for
everyone if it was for everyone then: restore the newest backup.
**Reject** and **Remove** delete pictures for good, so back up first when in doubt.

## Change the database

`npx wrangler d1 migrations create DB <what_changes>`, write the SQL, and deploy: what isn't applied yet is applied
first. Add only, since released apps keep talking to the server, and list a new column in `TABLES` in `worker.js`
(a new table in `backup.js` too).

Never deploy a version from before `0003_friends.sql` again: it would list private pets to everyone.

## Work on it

```bash
node --test test.js                                                  # the tests, no account needed
npx wrangler d1 migrations apply DB --local                          # a local database
npx wrangler dev --var ADMIN_KEY:local-test-password                 # http://localhost:8787
PETS_MARKET_URL=http://localhost:8787 python ../src/pets.py          # the app against it
```

## Limits

- Free plan: 1 GB of pictures (roughly 2,000 pets), 100,000 requests and 1,000 new files a day. Past a limit,
  requests fail until the next day.
- A shared sheet is at most 2 MB (the app converts larger PNGs), and at most 100 new pets a day are taken, everyone together.
- A person has at most 100 friends and 50 requests waiting, and sends 20 a day. At most 100 requests and 100 first friend
  codes a day are taken, everyone together.
- One request lists the 500 newest pets; add paging past that.
