import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { after, test } from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

// Load the actual TSX without opening a port or connecting to a device.
const vite = await createServer({
  server: { middlewareMode: true, hmr: false, watch: null },
  optimizeDeps: { noDiscovery: true },
});
after(async () => {
  await vite.close();
  delete globalThis.window;
});
globalThis.window = { location: { origin: "http://localhost:5173" } };
const { default: Dashboard } = await vite.ssrLoadModule("/src/pages/Dashboard.tsx");
const { emptyState } = await vite.ssrLoadModule("/src/types.ts");
const zone = {
  id: 1, name: "Front row", occupied: false, raw_occupied: false,
  people_count: 0, occupancy_duration_seconds: 0, auto_control_enabled: true,
  relay_ids: [1, 2],
};
const state = {
  ...emptyState,
  esp32: { connected: true },
  edge: { ...emptyState.edge, connected: true },
  mode: "automatic",
  zones: [zone],
  relays: ["Lights", "Fan", "Spare"].map((name, i) => ({
    id: i + 1, name, rated_wattage: 40, state: "off",
  })),
};
function render(overrides = {}, connected = true) {
  return renderToStaticMarkup(createElement(Dashboard, { state: { ...state, ...overrides }, connected }));
}
function switches(html) {
  return html.match(/<button\b[^>]*aria-label="Turn [^"]+"[^>]*>/g) ?? [];
}

test("each mapped relay has independent controls", () => {
  const html = render();
  assert.match(html, /Turn Lights on/);
  assert.match(html, /Turn Fan off/);
  assert.doesNotMatch(html, /Turn Spare/);
  assert.equal(switches(html).length, 4);
  for (const button of switches(html)) assert.doesNotMatch(button, /disabled/);
});

test("stale telemetry, offline hardware and emergency each lock every switch", () => {
  for (const html of [render({}, false), render({ esp32: { connected: false } }), render({ emergency: true })]) {
    assert.equal(switches(html).length, 4);
    for (const button of switches(html)) assert.match(button, /disabled/);
  }
  assert.match(render({}, false), /Controller status unavailable/);
  assert.match(render({ emergency: true }), /Emergency stop active/);
});

test("an unmapped zone cannot control another circuit", () => {
  const html = render({ zones: [{ ...zone, relay_ids: [] }] });
  assert.match(html, /No relay assigned/);
  assert.equal(switches(html).length, 0);
});

test("camera control follows capture state and waits for telemetry", () => {
  assert.match(render(), /Start camera/);
  assert.match(render({ camera: { ...state.camera, running: true } }), /Stop camera/);
  assert.match(render({}, false), /<button[^>]*camera-toggle[^>]*disabled/);
});

test("latency needs a live measurement", () => {
  assert.doesNotMatch(render(), /High latency|Within target/);
  const slow = { edge: { ...state.edge, round_trip_ms: 220 } };
  assert.match(render(slow), /High latency/);
  assert.doesNotMatch(render(slow, false), /High latency/);
});

test("secondary pages render before any hardware data arrives", async () => {
  for (const [page, props, expected] of [
    ["ZoneEditor", { cameraConnected: false, relays: [] }, /Zone studio/],
    ["Settings", { state: emptyState }, /Loading system settings/],
    ["Analytics", {}, /GRID TELEMETRY/],
    ["Logs", { events: [] }, /log/i],
  ]) {
    const { default: Page } = await vite.ssrLoadModule("/src/pages/" + page + ".tsx");
    assert.match(renderToStaticMarkup(createElement(Page, props)), expected);
  }
});

test("zone studio distributes loads evenly and supports multi-load assignment", async () => {
  const { distributeLoadsEvenly } = await vite.ssrLoadModule("/src/zoneLoads.ts");
  const baseZones = [
    { id: 1, name: "Zone 1", colour: "#22d3ee", enabled: true, zone_type: "rectangle", coordinates: [], relay_ids: [1, 2, 3], auto_control_enabled: true },
    { id: 2, name: "Zone 2", colour: "#34d399", enabled: true, zone_type: "rectangle", coordinates: [], relay_ids: [2], auto_control_enabled: true },
    { id: 3, name: "Zone 3", colour: "#f59e0b", enabled: true, zone_type: "rectangle", coordinates: [], relay_ids: [], auto_control_enabled: true },
  ];
  const threeEqual = distributeLoadsEvenly(baseZones, state.relays);
  assert.deepEqual(threeEqual.map(z => z.relay_ids), [[1], [2], [3]]);

  const fourRelays = [...state.relays, { id: 4, name: "Aux", rated_wattage: 15, state: "off" }];
  const fourSpread = distributeLoadsEvenly(baseZones, fourRelays);
  assert.deepEqual(fourSpread.map(z => z.relay_ids), [[1, 4], [2], [3]]);
});

test("permanent logo and favicon assets are wired into App and index.html", async () => {
  const { default: App } = await vite.ssrLoadModule("/src/App.tsx");
  const appHtml = renderToStaticMarkup(createElement(App));
  assert.match(appHtml, /src="\/visualec-logo\.svg"/);

  const indexHtml = fs.readFileSync(path.resolve("index.html"), "utf8");
  assert.match(indexHtml, /rel="icon"[^>]*href="\/favicon\.svg"/);
  assert.match(indexHtml, /href="\/favicon\.ico"/);
  assert.match(indexHtml, /href="\/apple-touch-icon\.png"/);
  for (const asset of ["favicon.svg", "favicon.ico", "favicon-16x16.png", "favicon-32x32.png", "apple-touch-icon.png", "visualec-logo.svg", "visualec-logo.png"]) {
    assert.ok(fs.existsSync(path.resolve("public", asset)), `missing public/${asset}`);
  }
});
