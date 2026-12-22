CREATE TABLE IF NOT EXISTS expiry (key TEXT PRIMARY KEY, deadline INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS workspace (
    key TEXT PRIMARY KEY, mode TEXT NOT NULL DEFAULT 'demo',
    revision INTEGER NOT NULL DEFAULT 0,
    assets TEXT NOT NULL DEFAULT '[]', observations TEXT NOT NULL DEFAULT '[]',
    analysis TEXT, scenario TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS inspection (
    workspace_key TEXT NOT NULL, mode TEXT NOT NULL, asset_id TEXT NOT NULL,
    status TEXT NOT NULL, note TEXT NOT NULL, updated_at TEXT NOT NULL, planned_date TEXT,
    PRIMARY KEY (workspace_key, mode, asset_id)
);
CREATE TABLE IF NOT EXISTS inspection_event (
    id INTEGER PRIMARY KEY AUTOINCREMENT, workspace_key TEXT NOT NULL, mode TEXT NOT NULL,
    asset_id TEXT NOT NULL, status TEXT NOT NULL, note TEXT NOT NULL,
    planned_date TEXT, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS event_lookup ON inspection_event(workspace_key, mode, asset_id, id);
