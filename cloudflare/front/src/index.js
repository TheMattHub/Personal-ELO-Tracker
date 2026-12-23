import { openSocket, shareChange } from "./live-game.js";

export { LiveGame } from "./live-game.js";

/* One object holds all groups. The hint only counts when it is first created. */
const clubObject = (env) => env.CLUB.get(env.CLUB.idFromName("main"), { locationHint: "weur" });

/* Files under public/ are served before this code runs. */
export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.protocol === "http:" && url.hostname !== "localhost" && url.hostname !== "127.0.0.1") {
      url.protocol = "https:";
      return Response.redirect(url.toString(), 301);
    }
    const club = clubObject(env);
    const socket = await openSocket(request, env, club);
    if (socket) return socket;
    const response = await club.fetch(request);
    ctx.waitUntil(shareChange(request, response, env));
    return response;
  },

  /* Every night. Answers 404 where the public demo is off, and nothing happens. */
  async scheduled(controller, env) {
    const response = await clubObject(env).fetch("https://club/demo/tidy", { method: "POST" });
    if (response.status !== 404 && !response.ok) throw new Error(`The demo clean-up answered ${response.status}`);
  },
};
