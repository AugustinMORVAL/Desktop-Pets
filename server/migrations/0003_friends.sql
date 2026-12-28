-- Friends, and pets only they can see. Pets already shared stay for everyone.
ALTER TABLE creators ADD COLUMN code TEXT;           -- what a friend types to ask; NULL until they get one
ALTER TABLE creators ADD COLUMN code_made INTEGER;   -- when they got their first one
CREATE UNIQUE INDEX creators_code ON creators (code);
-- JSON: "friends" (all of them), or a list of the creator ids picked; NULL: everyone. Anything but NULL is private.
ALTER TABLE pets ADD COLUMN viewers TEXT;
-- One row for two people, a < b. A row is never deleted when a friendship ends: restoring a backup would bring it back.
CREATE TABLE friends (
  a TEXT NOT NULL,
  b TEXT NOT NULL,
  asker TEXT NOT NULL,              -- which of the two asked
  state TEXT NOT NULL,              -- asked, friends, or gone (declined or removed)
  created INTEGER NOT NULL,         -- when they asked
  PRIMARY KEY (a, b)
);
CREATE INDEX friends_b ON friends (b);
