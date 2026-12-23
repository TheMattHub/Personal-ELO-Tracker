// Photographs every look for the picker: static/play/sets/<look>-<flavour>.webp, and the ace of each suit.
// Usage: node previews.cjs [look:flavour ...]  (needs Playwright with Chromium)
const fs = require("fs");
const http = require("http");
const path = require("path");
const { chromium } = require("playwright");

const PLAY = path.resolve(__dirname, "../../elo_club/static/play");
const TYPES = { ".js": "text/javascript" };
const PAGE = `<!doctype html><body style="margin:0"><div style="width:480px;height:360px"><canvas style="display:block;width:100%;height:100%"></canvas></div>
<script type="module">
import * as THREE from "/three-0.188.0.js";
import * as models from "/models.js";
import * as looks from "/looks.js";
import * as moves from "/moves.js";
import * as bits from "/bits.js";
import { Stage } from "/stage.js";
const sets = Object.fromEntries(["club", "lunch", "pals", "arcade", ...Object.keys(looks.LOOKS.carte.suits)].map((name) => [name, "/sets/" + name + ".bin"]));
const pairs = { osteria: ["denari", "bastoni"], piazza: ["coppe", "spade"], notte: ["bastoni", "coppe"] };
const canvas = document.querySelector("canvas");
const stage = new Stage({ THREE, models, looks, moves, bits, addresses: { sets }, sounds: { play() {} } }, canvas, { calm: true });
stage.manual = true;
stage.flip(false);
window.all = Object.entries(looks.LOOKS).flatMap(([name, look]) => Object.keys(look.flavours).map((flavour) => name + ":" + flavour)).concat(Object.keys(looks.LOOKS.carte.suits).map((suit) => "suit:" + suit));
window.photograph = async (look, flavour) => {
  if (look === "suit") return photographAce(flavour);
  const [white, black] = pairs[flavour] ?? pairs.osteria;
  await stage.dress(look, flavour, { white, black });
  const cast = { d5: "wk", e5: "wq", c4: "wn", d4: "wp", f4: "wb", e4: "wp", c6: "br", d6: "bp", e6: "bn", f6: "bq" };
  const only = new Map(Object.entries(cast).map(([square, [color, type]]) => [square, { color, type }]));
  stage.show(only);
  for (const actor of stage.actors.values()) {
    if (actor.type !== "n") actor.mesh.rotation.y = Math.PI + 0.35;
    else actor.mesh.rotation.y = Math.PI + 0.9;
  }
  stage.resize();
  Object.assign(stage.view, { turn: 0.1, tilt: -0.42, zoom: 0.44 });
  const fit = stage.fit.bind(stage);
  stage.fit = (tilt) => ({ ...fit(tilt), middle: -0.62 });
  stage.advance(0);
  const picture = canvas.toDataURL("image/webp", 0.75);
  stage.fit = fit;
  return picture;
};
async function photographAce(suit) {
  await stage.dress("carte", "osteria", { white: suit, black: suit });
  stage.show(new Map([["d4", { color: "w", type: "q" }]]));
  stage.actors.get("d4").mesh.rotation.y = Math.PI + 0.3;
  const box = canvas.parentNode.style;
  box.width = box.height = "160px";
  stage.resize();
  stage.boardGroup.visible = false;
  stage.scene.background.set("#f6dfae");
  const { aimCamera } = stage;
  stage.aimCamera = () => {
    aimCamera.call(stage);
    stage.camera.position.set(-0.5, 2, 6);
    stage.camera.lookAt(-0.5, 0.74, 0.5);
    stage.camera.zoom = 1.25;
    stage.camera.updateProjectionMatrix();
  };
  stage.advance(0);
  const picture = canvas.toDataURL("image/webp", 0.8);
  stage.aimCamera = aimCamera;
  stage.camera.zoom = 1;
  box.width = "480px";
  box.height = "360px";
  return picture;
}
</script>`;

(async () => {
  const server = http.createServer((request, response) => {
    if (request.url === "/") return response.setHeader("Content-Type", "text/html").end(PAGE);
    const file = path.join(PLAY, path.normalize(request.url));
    if (!file.startsWith(PLAY) || !fs.existsSync(file)) return response.writeHead(404).end();
    return response.setHeader("Content-Type", TYPES[path.extname(file)] ?? "application/octet-stream").end(fs.readFileSync(file));
  }).listen(0, "127.0.0.1");
  const browser = await chromium.launch();
  const page = await browser.newPage();
  page.on("pageerror", (error) => console.error(error));
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  await page.waitForFunction("window.photograph");
  const wanted = process.argv.length > 2 ? process.argv.slice(2) : await page.evaluate("all");
  for (const name of wanted) {
    const [look, flavour] = name.split(":");
    const data = await page.evaluate((args) => photograph(...args), [look, flavour]);
    fs.writeFileSync(path.join(PLAY, "sets", `${look}-${flavour}.webp`), Buffer.from(data.split(",")[1], "base64"));
  }
  await browser.close();
  server.close();
})();
