import { DurableObject } from "cloudflare:workers";

/* Paths of one game on the board, see elo_club/routes/play.py. */
const GAME_PATH = /^(\/groups\/[^/]+\/play\/(\d+))\/([a-z-]+)$/;

/* The people looking at one game. The app in the Club object owns the game; this object
   only passes changes on, so that nobody has to keep asking for them. Sockets hibernate:
   an open board costs nothing while its players think. */
export class LiveGame extends DurableObject {
  fetch() {
    const { 0: client, 1: server } = new WebSocketPair();
    this.ctx.acceptWebSocket(server);
    return new Response(null, { status: 101, webSocket: client });
  }

  announce(message) {
    for (const socket of this.ctx.getWebSockets()) {
      try {
        socket.send(message);
      } catch { /* Already gone. */ }
    }
  }

  webSocketMessage() { /* Moves arrive as normal requests, which the app checks. */ }

  webSocketClose(socket, code) {
    socket.close(code === 1005 || code === 1006 ? 1000 : code);
  }
}

const room = (env, gameId) => env.LIVE_GAME.get(env.LIVE_GAME.idFromName(gameId), { locationHint: "weur" });

/* Opens a socket for people who may see the game. Returns null for other requests. */
export async function openSocket(request, env, club) {
  const url = new URL(request.url);
  const [, page, gameId, action] = url.pathname.match(GAME_PATH) ?? [];
  if (action !== "live") return null;
  if (request.headers.get("Upgrade") !== "websocket") return new Response("Expected a WebSocket", { status: 426 });
  if (request.headers.get("Origin") !== url.origin) return new Response("Forbidden", { status: 403 });
  const allowed = await club.fetch(new URL(`${page}/state`, url), {
    headers: { Cookie: request.headers.get("Cookie") ?? "" },
    redirect: "manual",
  });
  await allowed.body?.cancel();
  if (allowed.status !== 200) return new Response("Forbidden", { status: 403 });
  return room(env, gameId).fetch(request);
}

/* After a player did something, tell everyone else at the board. */
export async function shareChange(request, response, env) {
  const [, , gameId] = request.method === "POST" ? new URL(request.url).pathname.match(GAME_PATH) ?? [] : [];
  if (!gameId || response.status >= 400) return;
  const isState = response.headers.get("Content-Type")?.includes("application/json");
  const copy = isState ? response.clone() : null;
  await room(env, gameId).announce(copy ? await copy.text() : "changed");
}
