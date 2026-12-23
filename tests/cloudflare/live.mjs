/* Opens a game's socket and checks that a change arrives through it. Prints "pushed".
   Usage: node live.mjs <play-page-url> <cookie> <origin>
   The Workers think they run at their public address, so <origin> is that address, as it
   is for a browser on the live site. */
const [, , playUrl, cookie, origin] = process.argv;
const post = (url, form) =>
  fetch(url, {
    method: "POST",
    redirect: "manual",
    headers: { cookie, "sec-fetch-site": "same-origin", accept: "application/json" },
    body: new URLSearchParams(form),
  });
const fail = (reason) => {
  console.log(reason);
  process.exit(1);
};
setTimeout(() => fail("nothing arrived in 20 seconds"), 20000);

const created = await post(playUrl, { mode: "online", opponent: "", color: "white", minutes: 5, increment: 0 });
if (created.status !== 302) fail(`creating a game answered ${created.status}`);
const game = playUrl.replace(/\/play$/, `/play/${created.headers.get("location").split("/").pop()}`);
const live = `${game.replace(/^http/, "ws")}/live`;

for (const [who, headers] of [
  ["a visitor who is not signed in", { origin }],
  ["another website", { cookie, origin: "https://elsewhere.example" }],
]) {
  const stranger = new WebSocket(live, { headers });
  await new Promise((resolve) => {
    stranger.onerror = resolve;
    stranger.onopen = () => fail(`${who} got a socket`);
  });
}

const socket = new WebSocket(live, { headers: { cookie, origin } });
socket.onerror = () => fail("the socket was refused");
socket.onopen = () => post(`${game}/cancel`, {});
socket.onmessage = (event) => {
  if (JSON.parse(event.data).status !== "cancelled") fail(`unexpected message ${event.data}`);
  console.log("pushed");
  process.exit(0);
};
