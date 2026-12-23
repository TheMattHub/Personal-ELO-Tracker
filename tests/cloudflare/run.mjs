/* Runs cloudflare/app/src/entry.py in Pyodide, the Python that Workers use, against
   Node's SQLite with the same calls a Durable Object offers. It covers the storage
   adapter, the request bridge, rollbacks and password hashing without a Cloudflare
   account. Usage: node run.mjs <python-packages-dir> */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { fileURLToPath } from "node:url";
import { loadPyodide } from "pyodide";

const root = fileURLToPath(new URL("../../", import.meta.url));
const db = new DatabaseSync(":memory:");
let rowsWritten = 0;
const storage = {
  sql: {
    exec(query, ...bindings) {
      for (const value of bindings) {
        assert.ok(value === null || ["string", "number", "bigint"].includes(typeof value), `bad binding ${value}`);
      }
      assert.ok(bindings.length <= 100, "a Durable Object accepts at most 100 bindings");
      assert.ok(!/^\s*(BEGIN|COMMIT|ROLLBACK|SAVEPOINT)/i.test(query), "transactions need transactionSync");
      if (/^\s*(INSERT|UPDATE|DELETE)/i.test(query)) rowsWritten += 1;
      if (!bindings.length && (query.match(/;/g) || []).length > 1) {
        db.exec(query);
        return { columnNames: [], raw: () => ({ toArray: () => [] }) };
      }
      const statement = db.prepare(query);
      const columnNames = statement.columns().map((column) => column.name);
      statement.setReturnArrays(true);
      const rows = columnNames.length ? statement.all(...bindings) : (statement.run(...bindings), []);
      return { columnNames, raw: () => ({ toArray: () => rows }) };
    },
  },
  transactionSync(callback) {
    db.exec("BEGIN");
    try {
      const result = callback();
      db.exec("COMMIT");
      return result;
    } catch (error) {
      db.exec("ROLLBACK");
      throw error;
    }
  },
};
db.exec("PRAGMA foreign_keys = ON");

const pyodide = await loadPyodide();
pyodide.mountNodeFS("/packages", process.argv[2]);
pyodide.mountNodeFS("/worker", `${root}cloudflare/app/src`);
pyodide.runPython(`
import sys, types
sys.path[:0] = ["/worker", "/packages"]
workers = types.ModuleType("workers")
class DurableObject:
    def __init__(self, ctx, env):
        self.ctx, self.env = ctx, env
class WorkerEntrypoint: pass
workers.DurableObject, workers.WorkerEntrypoint, workers.Response = DurableObject, WorkerEntrypoint, None
sys.modules["workers"] = workers
`);
const started = performance.now();
let club = pyodide.runPython("import entry; entry.Club")({ storage }, { SETUP_CODE: "gambit", PUBLIC_URL: "https://elo.test" });

const jar = new Map();
async function call(method, path, form, headers = {}) {
  const init = { method, headers: { cookie: [...jar].map((pair) => pair.join("=")).join("; "), ...headers } };
  if (form) init.body = form instanceof FormData ? form : new URLSearchParams(form);
  if (method === "POST") init.headers["sec-fetch-site"] ??= "same-origin";
  const response = await club.fetch(new Request(`https://elo.test${path}`, init));
  for (const cookie of response.headers.getSetCookie()) {
    assert.match(cookie, /HttpOnly/);
    assert.match(cookie, /Secure/);
    const [name, ...value] = cookie.split(";")[0].split("=");
    jar.set(name, value.join("="));
  }
  return { status: response.status, location: response.headers.get("location"), text: await response.text(), headers: response.headers };
}
const count = (table) => db.prepare(`SELECT COUNT(*) AS total FROM ${table}`).get().total;

let page = await call("GET", "/");
assert.equal(page.status, 200);
console.log(`first page after ${Math.round(performance.now() - started)} ms`);
assert.match(page.text, /static\/css\/base\.css\?v=[0-9a-f]{10}/);

const account = { name: "Matteo Tèst", email: "admin@elo.test", password: "password123" };
await call("POST", "/register", { ...account, setup_code: "wrong" });
assert.equal(count("users"), 0, "a wrong setup code must not create the admin");
page = await call("POST", "/register", { ...account, setup_code: "gambit" });
assert.equal(page.status, 302);
assert.equal(count("users"), 1);
assert.match(db.prepare("SELECT password_hash FROM users").get().password_hash, /^scrypt:/);

await call("POST", "/logout");
page = await call("POST", "/login", { email: account.email, password: "nope-nope" });
assert.equal(page.status, 200);
page = await call("POST", "/login", { email: account.email, password: account.password });
assert.equal(page.status, 302, "scrypt from the runtime must verify");

const forged = await call("POST", "/groups/create", { name: "x" }, { "sec-fetch-site": "cross-site" });
assert.equal(forged.status, 403);

/* Moving house: import an export made by the laptop version. */
const upload = new FormData();
upload.set("snapshot_file", new Blob([readFileSync(`${root}demo-data/sample-snapshot.json`)]), "export.json");
page = await call("POST", "/system/data", upload);
assert.equal(page.status, 302);
assert.equal(count("matches"), 15);
assert.equal(count("users"), 6, "the admin keeps an account next to the imported ones");

const admin = db.prepare("SELECT id FROM users WHERE email = ?").get(account.email).id;
db.prepare("INSERT INTO memberships (group_id, user_id, role) VALUES (1, ?, 'admin')").run(admin);
const slug = db.prepare("SELECT slug FROM groups_workspace").get().slug;
for (const path of ["", "/matches", "/stats", "/members", "/members/1", "/coffee", "/winners", "/seasons", "/tournaments",
  "/challenges", "/suggestions", "/head-to-head?left=1&right=2", "/teams", "/pgn", "/settings", "/play", "/export/matches.csv"]) {
  const before = performance.now();
  page = await call("GET", `/groups/${slug}${path}`);
  assert.equal(page.status, 200, `${path} answered ${page.status}`);
  if (["", "/stats"].includes(path)) console.log(`${path || "/dashboard"}: ${Math.round(performance.now() - before)} ms`);
}
for (const path of ["/account", "/system/data", "/invite-friends"]) assert.equal((await call("GET", path)).status, 200);

const match = { game_type: "standard", white_user_id: 1, black_user_id: 2, result: "white", played_at: "2026-12-20" };
rowsWritten = 0;
page = await call("POST", `/groups/${slug}/matches`, match);
assert.equal(page.status, 302);
assert.equal(count("matches"), 16);
console.log(`rows written for one match: ${rowsWritten}`);

/* A game on the board, from the first move to the result. */
page = await call("POST", `/groups/${slug}/play`, { mode: "shared", opponent: 1, color: "white", minutes: 5, increment: 0 });
assert.match(page.location, /\/play\/\d+$/);
const board = new URL(page.location, "https://elo.test").pathname;
assert.equal((await call("GET", board)).status, 200);
let state;
let slowest = 0;
for (const [ply, move] of "e2e4 e7e5 d1h5 b8c6 f1c4 g8f6 h5f7".split(" ").entries()) {
  const before = performance.now();
  page = await call("POST", `${board}/move`, { move, ply }, { accept: "application/json" });
  assert.equal(page.status, 200, page.text);
  state = JSON.parse(page.text);
  if (state.status === "playing") slowest = Math.max(slowest, performance.now() - before);
}
assert.equal(state.reason, "checkmate");
assert.ok(state.rating.white.delta > 0);
assert.equal(count("matches"), 17);
console.log(`slowest move: ${Math.round(slowest)} ms`);

/* A rejected match with a new guest must leave nothing behind. */
const users = count("users");
await call("POST", `/groups/${slug}/matches`, { ...match, white_user_id: "", white_use_guest: "1", white_guest_email: "ghost@elo.test", result: "banana" });
assert.equal(count("users"), users, "uncommitted writes must roll back");

page = await call("GET", "/healthz");
assert.deepEqual(JSON.parse(page.text), { status: "ok" });
assert.equal((await call("GET", "/nope")).status, 404);

/* The public demo, switched on for a site that already has data. */
const real = count("matches");
club = pyodide.runPython("entry.Club")({ storage }, { SETUP_CODE: "gambit", PUBLIC_URL: "https://elo.test", DEMO: "1" });
jar.clear();
assert.match((await call("GET", "/")).text, /action="\/demo"/);
const before = performance.now();
page = await call("POST", "/demo");
assert.equal(page.status, 302);
console.log(`demo club created in ${Math.round(performance.now() - before)} ms`);
const demo = (await call("GET", "/")).location;
assert.match(demo, /\/groups\/demo-/);
for (const path of ["", "/matches", "/play", "/members", "/tournaments"]) {
  assert.equal((await call("GET", `${new URL(demo, "https://elo.test").pathname}${path}`)).status, 200, `demo ${path}`);
}
assert.ok(count("matches") > real);
const tidy = async () => JSON.parse(await (await club.fetch(new Request("https://club/demo/tidy", { method: "POST" }))).text());
assert.deepEqual(await tidy(), { deleted: 0 });
db.exec("UPDATE groups_workspace SET demo_expires_at = date('now') WHERE demo_expires_at IS NOT NULL");
assert.deepEqual(await tidy(), { deleted: 1 });
assert.equal(count("matches"), real, "only the demo club may be deleted");
assert.equal(count("users WHERE is_guest = 1"), 0);
console.log("Cloudflare runtime test passed");
process.exit(0);
