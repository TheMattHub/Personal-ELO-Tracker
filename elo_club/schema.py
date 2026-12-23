"""Database schema. Every statement is safe to run again on an existing database."""

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_placeholder INTEGER NOT NULL DEFAULT 0,
    -- Unused since memberships.is_retired. Kept so old exports can still be imported.
    is_former_employee INTEGER NOT NULL DEFAULT 0,
    is_site_admin INTEGER NOT NULL DEFAULT 0,
    -- Visitors and made-up players of the public demo. See services/demo.py.
    is_guest INTEGER NOT NULL DEFAULT 0,
    placeholder_created_by INTEGER,
    selected_title TEXT,
    bio TEXT,
    favorite_opening TEXT,
    avatar_upload_data TEXT,
    avatar_upload_format TEXT,
    avatar_version TEXT,
    avatar_color TEXT NOT NULL DEFAULT '#b5472f',
    avatar_icon TEXT NOT NULL DEFAULT 'initials',
    tagline TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (placeholder_created_by) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS groups_workspace (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    description TEXT,
    company_domain TEXT,
    invite_code TEXT NOT NULL,
    starting_rating INTEGER NOT NULL DEFAULT 1200,
    default_k_factor INTEGER NOT NULL DEFAULT 24,
    created_by INTEGER NOT NULL,
    -- The day a demo club is deleted. NULL for real clubs, which never are.
    demo_expires_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS teams (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    color TEXT NOT NULL DEFAULT '#247ba0',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (group_id) REFERENCES groups_workspace (id)
);

CREATE TABLE IF NOT EXISTS memberships (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    team_id INTEGER,
    role TEXT NOT NULL DEFAULT 'member',
    is_active INTEGER NOT NULL DEFAULT 1,
    is_retired INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(group_id, user_id),
    FOREIGN KEY (group_id) REFERENCES groups_workspace (id),
    FOREIGN KEY (user_id) REFERENCES users (id),
    FOREIGN KEY (team_id) REFERENCES teams (id)
);

CREATE TABLE IF NOT EXISTS seasons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    reset_ratings INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (group_id) REFERENCES groups_workspace (id)
);

CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL,
    season_id INTEGER,
    game_type TEXT NOT NULL DEFAULT 'standard' CHECK(game_type IN ('standard', 'one_arm_one_brain')),
    white_user_id INTEGER NOT NULL,
    white_partner_user_id INTEGER,
    black_user_id INTEGER NOT NULL,
    black_partner_user_id INTEGER,
    result TEXT NOT NULL CHECK(result IN ('white', 'black', 'draw')),
    played_at TEXT NOT NULL,
    time_control_label TEXT,
    time_control_base_seconds INTEGER,
    time_control_increment_seconds INTEGER,
    white_instruction_clarity INTEGER,
    black_instruction_clarity INTEGER,
    confirmation_status TEXT NOT NULL DEFAULT 'confirmed' CHECK(confirmation_status IN ('pending', 'confirmed')),
    confirmed_by INTEGER,
    opening_name TEXT,
    opening_code TEXT,
    pgn_text TEXT,
    notes TEXT,
    reported_by INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT,
    deleted_at TEXT,
    FOREIGN KEY (group_id) REFERENCES groups_workspace (id),
    FOREIGN KEY (season_id) REFERENCES seasons (id),
    FOREIGN KEY (white_user_id) REFERENCES users (id),
    FOREIGN KEY (white_partner_user_id) REFERENCES users (id),
    FOREIGN KEY (black_user_id) REFERENCES users (id),
    FOREIGN KEY (black_partner_user_id) REFERENCES users (id),
    FOREIGN KEY (confirmed_by) REFERENCES users (id),
    FOREIGN KEY (reported_by) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS rating_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL,
    season_id INTEGER,
    match_id INTEGER NOT NULL,
    ladder_type TEXT NOT NULL DEFAULT 'standard',
    user_id INTEGER NOT NULL,
    rating_before REAL NOT NULL,
    rating_after REAL NOT NULL,
    delta REAL NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (group_id) REFERENCES groups_workspace (id),
    FOREIGN KEY (season_id) REFERENCES seasons (id),
    FOREIGN KEY (match_id) REFERENCES matches (id),
    FOREIGN KEY (user_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS tournaments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    format TEXT NOT NULL DEFAULT 'round_robin' CHECK(format IN ('round_robin', 'knockout', 'swiss')),
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'active', 'completed')),
    created_by INTEGER NOT NULL,
    winner_user_id INTEGER,
    is_rated INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (group_id) REFERENCES groups_workspace (id),
    FOREIGN KEY (created_by) REFERENCES users (id),
    FOREIGN KEY (winner_user_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS tournament_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tournament_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    UNIQUE(tournament_id, user_id),
    FOREIGN KEY (tournament_id) REFERENCES tournaments (id),
    FOREIGN KEY (user_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS tournament_games (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tournament_id INTEGER NOT NULL,
    white_user_id INTEGER NOT NULL,
    black_user_id INTEGER NOT NULL,
    result TEXT CHECK(result IN ('white', 'black', 'draw')),
    round_name TEXT,
    played_at TEXT,
    match_id INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tournament_id) REFERENCES tournaments (id),
    FOREIGN KEY (white_user_id) REFERENCES users (id),
    FOREIGN KEY (black_user_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS challenges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL,
    challenger_user_id INTEGER NOT NULL,
    challenged_user_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'accepted', 'declined', 'completed')),
    source TEXT NOT NULL DEFAULT 'manual',
    message TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    responded_at TEXT,
    match_id INTEGER,
    FOREIGN KEY (group_id) REFERENCES groups_workspace (id),
    FOREIGN KEY (challenger_user_id) REFERENCES users (id),
    FOREIGN KEY (challenged_user_id) REFERENCES users (id),
    FOREIGN KEY (match_id) REFERENCES matches (id)
);

CREATE TABLE IF NOT EXISTS coffee_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL,
    debtor_user_id INTEGER NOT NULL,
    creditor_user_id INTEGER NOT NULL,
    amount INTEGER NOT NULL DEFAULT 1,
    reason TEXT,
    entry_type TEXT NOT NULL DEFAULT 'manual',
    source_match_id INTEGER,
    is_settled INTEGER NOT NULL DEFAULT 0,
    created_by INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    settled_at TEXT,
    FOREIGN KEY (group_id) REFERENCES groups_workspace (id),
    FOREIGN KEY (debtor_user_id) REFERENCES users (id),
    FOREIGN KEY (creditor_user_id) REFERENCES users (id),
    FOREIGN KEY (source_match_id) REFERENCES matches (id),
    FOREIGN KEY (created_by) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS signup_notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    new_user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (new_user_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS signup_notification_reads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    notification_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    read_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(notification_id, user_id),
    FOREIGN KEY (notification_id) REFERENCES signup_notifications (id),
    FOREIGN KEY (user_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_achievements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    group_id INTEGER,
    achievement_key TEXT NOT NULL,
    source_match_id INTEGER,
    source_season_id INTEGER,
    is_seen INTEGER NOT NULL DEFAULT 0,
    unlocked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, achievement_key),
    FOREIGN KEY (user_id) REFERENCES users (id),
    FOREIGN KEY (group_id) REFERENCES groups_workspace (id),
    FOREIGN KEY (source_match_id) REFERENCES matches (id),
    FOREIGN KEY (source_season_id) REFERENCES seasons (id)
);

-- Games on the in-app board. Times are milliseconds; "moves" and "notation" are separated by spaces.
CREATE TABLE IF NOT EXISTS live_games (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('online', 'shared')),
    status TEXT NOT NULL CHECK(status IN ('waiting', 'playing', 'finished', 'cancelled')),
    created_by INTEGER NOT NULL,
    invited_user_id INTEGER,
    white_user_id INTEGER,
    black_user_id INTEGER,
    base_seconds INTEGER,
    increment_seconds INTEGER NOT NULL DEFAULT 0,
    moves TEXT NOT NULL DEFAULT '',
    notation TEXT NOT NULL DEFAULT '',
    white_ms INTEGER,
    black_ms INTEGER,
    turn_started_ms INTEGER NOT NULL DEFAULT 0,
    draw_offer TEXT,
    result TEXT CHECK(result IN ('white', 'black', 'draw')),
    end_reason TEXT,
    match_id INTEGER,
    rematch_id INTEGER,
    white_suit TEXT,
    black_suit TEXT,
    variant TEXT NOT NULL DEFAULT 'standard',
    start_fen TEXT,
    rated INTEGER NOT NULL DEFAULT 1,
    -- Braccio Mente, two against two: white_user_id and black_user_id call a piece, the partners
    -- move it. "called" is the letter of the piece until it has moved.
    team INTEGER NOT NULL DEFAULT 0,
    white_partner_user_id INTEGER,
    black_partner_user_id INTEGER,
    called TEXT,
    -- Who the computer plays as, see services/bots.py. Its seat has no user. "helped" counts
    -- hints and take-backs: with help there is no crown.
    bot TEXT,
    helped INTEGER NOT NULL DEFAULT 0,
    version INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (group_id) REFERENCES groups_workspace (id),
    FOREIGN KEY (created_by) REFERENCES users (id),
    FOREIGN KEY (invited_user_id) REFERENCES users (id),
    FOREIGN KEY (white_user_id) REFERENCES users (id),
    FOREIGN KEY (black_user_id) REFERENCES users (id),
    FOREIGN KEY (white_partner_user_id) REFERENCES users (id),
    FOREIGN KEY (black_partner_user_id) REFERENCES users (id),
    FOREIGN KEY (match_id) REFERENCES matches (id),
    FOREIGN KEY (rematch_id) REFERENCES live_games (id)
);

-- Tables below hold instance state and are never part of an export.

CREATE TABLE IF NOT EXISTS instance_secrets (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS failed_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bucket TEXT NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS password_resets (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS backups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reason TEXT NOT NULL,
    day TEXT NOT NULL,
    created_at TEXT NOT NULL,
    payload TEXT NOT NULL
);
"""

INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_memberships_user ON memberships (user_id);
CREATE INDEX IF NOT EXISTS idx_matches_group ON matches (group_id, played_at);
CREATE INDEX IF NOT EXISTS idx_rating_history_group ON rating_history (group_id, ladder_type);
CREATE INDEX IF NOT EXISTS idx_rating_history_match ON rating_history (match_id);
CREATE INDEX IF NOT EXISTS idx_coffee_group ON coffee_ledger (group_id);
CREATE INDEX IF NOT EXISTS idx_challenges_group ON challenges (group_id);
CREATE INDEX IF NOT EXISTS idx_tournament_games_tournament ON tournament_games (tournament_id);
CREATE INDEX IF NOT EXISTS idx_live_games_group ON live_games (group_id, status);
CREATE INDEX IF NOT EXISTS idx_live_games_status ON live_games (status);
CREATE INDEX IF NOT EXISTS idx_failed_attempts ON failed_attempts (bucket, created_at);
CREATE INDEX IF NOT EXISTS idx_user_achievements_group ON user_achievements (group_id);
CREATE INDEX IF NOT EXISTS idx_seasons_group ON seasons (group_id);
CREATE INDEX IF NOT EXISTS idx_tournaments_group ON tournaments (group_id);
CREATE INDEX IF NOT EXISTS idx_teams_group ON teams (group_id);
"""

# The demo deletes clubs and people every day. For each deleted row SQLite looks for others that
# still point to it, and without an index it would read whole tables to do so.
DEMO_INDEX_SQL = "".join(
    f"CREATE INDEX IF NOT EXISTS demo_{table}_{column} ON {table} ({column}) WHERE {column} IS NOT NULL;\n"
    for table, columns in {
        "users": ["placeholder_created_by"],
        "groups_workspace": ["created_by", "demo_expires_at"],
        "memberships": ["team_id"],
        "matches": ["season_id", "white_user_id", "white_partner_user_id", "black_user_id", "black_partner_user_id",
                    "confirmed_by", "reported_by"],
        "rating_history": ["season_id", "user_id"],
        "tournaments": ["created_by", "winner_user_id"],
        "tournament_entries": ["user_id"],
        "tournament_games": ["white_user_id", "black_user_id"],
        "challenges": ["challenger_user_id", "challenged_user_id", "match_id"],
        "coffee_ledger": ["debtor_user_id", "creditor_user_id", "source_match_id", "created_by"],
        "signup_notifications": ["new_user_id"],
        "signup_notification_reads": ["user_id"],
        "user_achievements": ["source_match_id", "source_season_id"],
        "live_games": ["created_by", "invited_user_id", "white_user_id", "black_user_id", "white_partner_user_id",
                       "black_partner_user_id", "match_id", "rematch_id"],
    }.items()
    for column in columns
)

# Tables included in exports, in an order that satisfies foreign keys.
TRACKED_TABLES = [
    "users",
    "groups_workspace",
    "teams",
    "memberships",
    "seasons",
    "matches",
    "rating_history",
    "tournaments",
    "tournament_entries",
    "tournament_games",
    "challenges",
    "coffee_ledger",
    "signup_notifications",
    "signup_notification_reads",
    "app_meta",
    "user_achievements",
    "live_games",
]

# Columns added after the first release: (table, column, definition).
ADDED_COLUMNS = [
    ("users", "bio", "TEXT"),
    ("users", "is_placeholder", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "is_former_employee", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "is_site_admin", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "is_guest", "INTEGER NOT NULL DEFAULT 0"),
    ("groups_workspace", "demo_expires_at", "TEXT"),
    ("users", "placeholder_created_by", "INTEGER"),
    ("users", "selected_title", "TEXT"),
    ("users", "avatar_upload_data", "TEXT"),
    ("users", "avatar_upload_format", "TEXT"),
    ("users", "avatar_version", "TEXT"),
    ("users", "favorite_opening", "TEXT"),
    ("users", "avatar_color", "TEXT NOT NULL DEFAULT '#b5472f'"),
    ("users", "avatar_icon", "TEXT NOT NULL DEFAULT 'initials'"),
    ("users", "tagline", "TEXT"),
    ("tournaments", "is_rated", "INTEGER NOT NULL DEFAULT 0"),
    ("tournament_games", "match_id", "INTEGER"),
    ("matches", "game_type", "TEXT NOT NULL DEFAULT 'standard'"),
    ("matches", "time_control_label", "TEXT"),
    ("matches", "time_control_base_seconds", "INTEGER"),
    ("matches", "time_control_increment_seconds", "INTEGER"),
    ("matches", "opening_name", "TEXT"),
    ("matches", "opening_code", "TEXT"),
    ("matches", "white_partner_user_id", "INTEGER"),
    ("matches", "black_partner_user_id", "INTEGER"),
    ("matches", "white_instruction_clarity", "INTEGER"),
    ("matches", "black_instruction_clarity", "INTEGER"),
    ("matches", "confirmation_status", "TEXT NOT NULL DEFAULT 'confirmed'"),
    ("matches", "confirmed_by", "INTEGER"),
    ("matches", "pgn_text", "TEXT"),
    ("memberships", "team_id", "INTEGER"),
    ("memberships", "is_retired", "INTEGER NOT NULL DEFAULT 0"),
    ("seasons", "end_date", "TEXT"),
    ("rating_history", "ladder_type", "TEXT NOT NULL DEFAULT 'standard'"),
    ("coffee_ledger", "entry_type", "TEXT NOT NULL DEFAULT 'manual'"),
    ("coffee_ledger", "source_match_id", "INTEGER"),
    ("challenges", "source", "TEXT NOT NULL DEFAULT 'manual'"),
    ("live_games", "white_suit", "TEXT"),
    ("live_games", "black_suit", "TEXT"),
    ("live_games", "variant", "TEXT NOT NULL DEFAULT 'standard'"),
    ("live_games", "start_fen", "TEXT"),
    ("live_games", "rated", "INTEGER NOT NULL DEFAULT 1"),
    ("live_games", "team", "INTEGER NOT NULL DEFAULT 0"),
    ("live_games", "white_partner_user_id", "INTEGER"),
    ("live_games", "black_partner_user_id", "INTEGER"),
    ("live_games", "called", "TEXT"),
    ("live_games", "bot", "TEXT"),
    ("live_games", "helped", "INTEGER NOT NULL DEFAULT 0"),
]
