/* Files under public/ are served before this code runs. */
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.protocol === "http:" && url.hostname !== "localhost" && url.hostname !== "127.0.0.1") {
      url.protocol = "https:";
      return Response.redirect(url.toString(), 301);
    }
    /* One object holds all groups. The hint only counts when it is first created. */
    const club = env.CLUB.get(env.CLUB.idFromName("main"), { locationHint: "weur" });
    return club.fetch(request);
  },
};
