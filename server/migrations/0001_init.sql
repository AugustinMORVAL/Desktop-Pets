-- IF NOT EXISTS: the database deployed before migrations already has these tables.
CREATE TABLE IF NOT EXISTS creators (
  id TEXT PRIMARY KEY,              -- a hash of the creator's key
  name TEXT NOT NULL,
  approved INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pets (
  id TEXT PRIMARY KEY,
  creator_id TEXT NOT NULL,
  name TEXT NOT NULL,
  species TEXT NOT NULL,
  config TEXT NOT NULL,             -- pet.json's flip, frames and boxes
  version TEXT NOT NULL,            -- which sheet and preview in KV are current
  downloads INTEGER NOT NULL DEFAULT 0,
  created INTEGER NOT NULL,
  UNIQUE (creator_id, name)
);
CREATE TABLE IF NOT EXISTS families (
  id TEXT PRIMARY KEY,
  creator_id TEXT NOT NULL,
  name TEXT NOT NULL,
  pets TEXT NOT NULL,               -- JSON list of pet ids
  created INTEGER NOT NULL,
  UNIQUE (creator_id, name)
);
