# The marketplace runs on a small server, without accounts

People share pets and families through a Cloudflare Worker (`server/`) with D1 for the records and KV for the
pictures. There is no login: the app makes a random key the first time you share, the server knows a creator by a
hash of it, and only that key can change or remove what it shared. What is shared is listed at once: nobody
approves it first. The owner removes what shouldn't be there on `/admin`.

We chose this over a GitHub repository (every upload would need a merge, and the app would need a token in it),
Supabase (a free project pauses after a week without use), Firebase storage and Cloudflare R2 (both want a payment
card). The price is a server of our own to keep running.

Consequences: a lost key is a lost profile (the app lets you copy it); a creator's name is only a label, so
moderation is what stops impersonation; the app's side (`market.py`) stays Qt-free and stdlib only (ADR 0001).
