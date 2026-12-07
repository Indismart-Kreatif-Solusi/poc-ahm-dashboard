"use strict";

const $ = (id) => document.getElementById(id);
const login = $("login");
const zone = $("zone");
const camera = $("camera");
const table = $("snapshot-table");
const snapshotEvent = "camera.event_counts.snapshot";
let token = "";
let connection = null;
let pendingAction = false;

async function api(path, { payload, signal } = {}) {
  const headers = token ? { Authorization: `Bearer ${token}` } : {};
  if (payload) headers["Content-Type"] = "application/json";
  const response = await fetch(`/api/${path}`, {
    method: payload ? "POST" : "GET", headers, body: payload && JSON.stringify(payload), signal, cache: "no-store",
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    const detail = typeof error?.detail === "string" ? `: ${error.detail}` : "";
    throw new Error(`HTTP ${response.status}${detail}`);
  }
  return response;
}

function updateControls() {
  $("sign-in").disabled = pendingAction;
  zone.disabled = !token || connection !== null;
  $("connect").disabled = zone.disabled;
  $("disconnect").disabled = connection === null;
  camera.disabled = pendingAction || !token || camera.options.length === 1;
  $("send").disabled = camera.disabled || !camera.value;
}

function disconnect(message = "Koneksi diputus.") {
  connection?.abort();
  connection = null;
  $("stream-status").textContent = message;
  updateControls();
}

function clearSnapshot() {
  table.hidden = $("raw-snapshot").hidden = true;
  table.tBodies[0].replaceChildren();
  $("payload").textContent = "";
  $("snapshot-status").textContent = "Belum ada snapshot.";
}

api("target").then((response) => response.json()).then(({ api, database }) => {
  $("target").textContent = `Target API: ${api} · DB: ${database}`;
}).catch((error) => { $("target").textContent = error.message; });

login.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (pendingAction) return;
  pendingAction = true;
  const credentials = Object.fromEntries(new FormData(login));
  token = "";
  disconnect("Belum tersambung.");
  clearSnapshot();
  $("login-status").textContent = "Menghubungkan akun dev…";
  $("write-status").textContent = "";
  try {
    token = (await (await api("login", { payload: credentials })).json()).access_token;
    const { cameras, zones } = await (await api("catalog")).json();
    zone.replaceChildren(new Option("Semua zona", ""), ...zones.map((z) => new Option(z.name, z.id)));
    camera.replaceChildren(new Option("Pilih kamera", ""), ...cameras.map((c) =>
      new Option(`${c.code} · ${c.name} (${c.zone.name})`, c.id)));
    login.elements.password.value = "";
    $("login-status").textContent = cameras.length ? "Masuk berhasil." : "Masuk berhasil, tetapi belum ada kamera.";
  } catch (error) {
    token = "";
    $("login-status").textContent = error.message;
  } finally {
    pendingAction = false;
    updateControls();
  }
});

function showSnapshot(payload, sequence, filter) {
  const rows = payload.data.map((item) => {
    const row = document.createElement("tr");
    for (const text of [`${item.camera.code} · ${item.camera.name}`, item.zone.name, item.event_count]) {
      row.insertCell().textContent = text;
    }
    return row;
  });
  table.tBodies[0].replaceChildren(...rows);
  table.hidden = rows.length === 0;
  $("payload").textContent = JSON.stringify(payload, null, 2);
  $("raw-snapshot").hidden = false;
  $("snapshot-status").textContent = `Snapshot #${sequence} · ${filter} · ${rows.length} kamera · ${new Date().toLocaleTimeString()}`;
}

$("stream").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (connection || !token) return;
  const controller = new AbortController();
  connection = controller;
  const filter = zone.selectedOptions[0].textContent;
  const path = zone.value ? `stream?zone_id=${encodeURIComponent(zone.value)}` : "stream";
  clearSnapshot();
  $("stream-status").textContent = "Menunggu snapshot pertama…";
  updateControls();
  let sequence = 0;
  let pending = "";
  try {
    const response = await api(path, { signal: controller.signal });
    for await (const chunk of response.body.pipeThrough(new TextDecoderStream())) {
      if (controller.signal.aborted) return;
      pending += chunk;
      let separator;
      while ((separator = /\r?\n\r?\n/.exec(pending))) {
        const lines = pending.slice(0, separator.index).split(/\r?\n/);
        pending = pending.slice(separator.index + separator[0].length);
        if (!lines.includes(`event: ${snapshotEvent}`)) continue;
        const data = lines.filter((line) => line.startsWith("data:")).map((line) => line.slice(5)).join("\n");
        showSnapshot(JSON.parse(data), ++sequence, filter);
        $("stream-status").textContent = `Tersambung · ${filter}`;
      }
    }
    if (connection === controller) disconnect("Stream ditutup. Sambungkan ulang; masuk lagi jika token kedaluwarsa.");
  } catch (error) {
    if (connection === controller) disconnect(error.message);
  }
});

$("disconnect").addEventListener("click", () => disconnect());
camera.addEventListener("change", updateControls);

$("detection").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (pendingAction || !token || !camera.value) return;
  pendingAction = true;
  updateControls();
  $("write-status").textContent = "Menyimpan deteksi uji…";
  try {
    const payload = { camera_id: Number(camera.value) };
    const result = await (await api("detections", { payload })).json();
    $("write-status").textContent = `Tersimpan · kamera #${result.camera_id}, zona #${result.zone_id}.`;
  } catch (error) {
    $("write-status").textContent = error.message;
  } finally {
    pendingAction = false;
    updateControls();
  }
});
