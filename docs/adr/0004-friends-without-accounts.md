# Friends and private pets, without accounts

A pet can be shared with the maker's friends only: all of them, or the ones picked. There is still no login (ADR
0003): the key in each app proves who asks, and two people become friends when one types the other's **friend code** and
the other accepts.

- The code is random and separate from the creator id, because that id is public: it is in `/catalog`. A code only lets
  someone ask, and doesn't say whose it is until they accept. A new code stops the old one; friends stay.
- `pets.viewers` is NULL for everyone, else JSON: `"friends"` or a list of creator ids. Anything but NULL is private.
  An app that says nothing about it leaves it as it is, so an old app never makes a private pet public.
- Who may see a private pet is worked out from the database at each reading, for its pictures too. We didn't use
  secret picture addresses: they would go on working after a friend is removed. The price is one database read per picture.
- Anyone else gets the answer for a pet that is gone, never "not allowed": that would say it exists.
- A friendship that ends keeps its row, as `gone`. Restoring a backup adds back missing rows, so a deleted one would
  come back.
- In the app, friends have a page of their own. What they share never shows on the Marketplace page, so nobody has to
  wonder whether a pet there is public.

Consequences: the marketplace's owner can see private pets (`/admin`, backups), and the app says so. A friend who added
a pet keeps their copy. A server from before this must not be deployed again: it would list private pets to everyone.
