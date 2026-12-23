"use strict";

const $ = (selector, root = document) => root.querySelector(selector);

/** Build an element. Text always goes in as text, so device names cannot inject markup. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat().filter(c => c !== null && c !== undefined && c !== false));
  return node;
}
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  return svg;
}
let toastTimer;
function toast(message) {
  const box = $("#toast");
  box.textContent = message;
  box.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.classList.remove("show"), 2600);
}

const NAV = [["overview", "Overview"], ["processor", "Processor & memory"], ["battery", "Battery"],
  ["storage", "Storage"], ["graphics", "Graphics & screens"], ["devices", "Network & devices"],
  ["system", "System"], ["live", "Live"], ["tests", "Hardware tests"]];

const state = { page: "overview", scan: null, scanning: false, leave: null, scroll: {}, verdicts: {}, update: null };

/* ---------------------------------------------------------------- navigation */

function show(page, target) {
  if (state.leave) { state.leave(); state.leave = null; }
  const main = $("#page");
  state.scroll[state.page] = main.scrollTop;
  state.page = page;
  document.querySelectorAll("#nav .nav-item").forEach(b =>
    b.dataset.page === page ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  main.replaceChildren(...(VIEWS[page] || (() => dataPage(page)))());
  main.scrollTop = target ? 0 : state.scroll[page] || 0;
  if (document.activeElement === document.body) main.focus({ preventScroll: true });
  if (target) {
    const row = [...main.querySelectorAll(".row")].find(r => r.dataset.key === target);
    if (row) { row.scrollIntoView({ block: "center" }); row.classList.add("hit"); }
  }
}
const heading = (title, text, ...actions) =>
  el("div", { class: "head" }, el("div", {}, el("h1", {}, title), text && el("p", {}, text)), ...actions);

/* ---------------------------------------------------------------- data pages */

function row(label, value, key) {
  const missing = value === null || value === undefined || value === "";
  const cell = el("b", { class: missing ? "none" : null }, missing ? "Not reported" : String(value));
  if (missing) return el("div", { class: "row", "data-key": key }, el("span", {}, label), cell);
  return el("button", { class: "row", title: "Click to copy", "data-key": key, onclick: async () => {
    await navigator.clipboard.writeText(String(value)).then(() => toast(`Copied: ${label}`), () => toast("Could not copy"));
  } }, el("span", {}, label), cell);
}
function meter(percent, tone) {
  const fill = el("i");
  requestAnimationFrame(() => requestAnimationFrame(() => { fill.style.width = `${percent}%`; }));
  return el("div", { class: `meter ${tone === "bad" ? "bad" : ""}` }, fill);
}
function block(section, page, index) {
  return el("section", { class: "card block" },
    el("header", {}, el("h2", {}, section.title),
      section.badge && el("span", { class: `badge ${section.tone}` }, section.badge)),
    section.bar && meter(section.bar.percent, section.bar.tone),
    section.fields.map(([label, value]) => row(label, value, `${page}/${index}/${label}`)),
    section.note && el("p", { class: "note" }, section.note));
}
function dataPage(id) {
  const page = state.scan.pages.find(p => p.id === id);
  const admin = id === "storage" && !state.scan.admin &&
    el("button", { class: "btn small", onclick: runAsAdmin }, "Scan as administrator");
  return [heading(page.title, null, admin),
    el("div", { class: "columns" }, page.sections.map((s, i) => block(s, id, i)))];
}
async function runAsAdmin() {
  const result = await pywebview.api.restart_as_admin();
  if (!result.ok) toast(result.message);
}

/* ------------------------------------------------------------------ overview */

function ring(score) {
  const holder = el("div", { class: "ring" });
  holder.innerHTML = `<svg viewBox="0 0 120 120"><circle cx="60" cy="60" r="53"/><circle cx="60" cy="60" r="53" pathLength="100"/></svg>`;
  holder.append(el("div", {}, el("strong", {}, String(score)), "out of 100"));
  const arc = holder.querySelector("circle:last-child");
  requestAnimationFrame(() => requestAnimationFrame(() => { arc.style.strokeDashoffset = 100 - score; }));
  return holder;
}
function overview() {
  const { score, cards, name, scanned_at, incomplete } = state.scan;
  const costly = score.issues.filter(i => i.points > 0).length;
  const summary = costly ? `${costly} finding${costly > 1 ? "s" : ""} lowered the score. Each one shows its cost below.`
    : "Nothing measured lowered the score.";
  return [heading(name || "This computer", `Scanned ${scanned_at}`),
    incomplete.length ? el("div", { class: "card flash" }, "Some readings did not come back this time. Scan again to fill them in.") : null,
    el("section", { class: "card hero" }, ring(score.value),
      el("div", {}, el("h1", {}, score.grade), el("p", {}, summary),
        el("p", {}, "The score counts only what was measured. Anything Windows does not report is left out."))),
    el("div", { class: "tiles" }, cards.map(c => el("button", { class: "card tile", onclick: () => show(c.page) },
      el("span", {}, c.label), el("b", {}, c.value || "Not reported"), el("small", {}, c.detail || "")))),
    el("div", { class: "split" },
      el("section", { class: "card" }, el("h2", {}, score.issues.length ? "Worth knowing" : "Nothing to flag"),
        el("ul", {}, score.issues.length ? score.issues.map(i => el("li", {},
          el("div", {}, i.title, el("small", {}, i.detail)), el("em", {}, i.points ? `−${i.points}` : "No cost")))
          : el("li", {}, "No problems were measured."))),
      el("section", { class: "card" }, el("h2", {}, "Checked out"),
        el("ul", {}, score.good.map(g => el("li", {}, g))))),
  ].filter(Boolean);
}

/* ---------------------------------------------------------------------- live */

const size = bytes => bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB/s` : `${Math.round(bytes / 1024)} KB/s`;
const history = { cpu: [], memory: [], disk: [], net: [] };

function chart(canvas, values, ceiling) {
  const ratio = devicePixelRatio, width = canvas.clientWidth, height = canvas.clientHeight;
  if (!width) return;
  if (canvas.width !== Math.round(width * ratio)) { canvas.width = Math.round(width * ratio); canvas.height = Math.round(height * ratio); }
  const g = canvas.getContext("2d"), top = Math.max(ceiling || 0, ...values, 1), step = width / 59;
  const css = getComputedStyle(document.documentElement);
  g.setTransform(ratio, 0, 0, ratio, 0, 0);
  g.clearRect(0, 0, width, height);
  g.strokeStyle = css.getPropertyValue("--track");
  g.beginPath(); g.moveTo(0, height - 1); g.lineTo(width, height - 1); g.stroke();
  if (values.length < 2) return;
  const start = width - (values.length - 1) * step;
  g.beginPath();
  values.forEach((v, i) => g.lineTo(start + i * step, height - 2 - (v / top) * (height - 6)));
  g.strokeStyle = css.getPropertyValue("--orange"); g.lineWidth = 2; g.lineJoin = "round"; g.stroke();
  g.lineTo(width, height); g.lineTo(start, height); g.closePath();
  g.globalAlpha = .13; g.fillStyle = css.getPropertyValue("--orange"); g.fill(); g.globalAlpha = 1;
}
function live() {
  const make = (title) => {
    const parts = { side: el("span"), value: el("strong", {}, "–"), canvas: el("canvas", { "aria-hidden": true }) };
    parts.card = el("section", { class: "card" }, el("header", {}, el("h2", {}, title), parts.side), parts.value, parts.canvas);
    return parts;
  };
  const cpu = make("Processor"), memory = make("Memory"), disk = make("Disk"), net = make("Network");
  const extra = el("div", { class: "card block" });
  const push = (name, value) => { history[name].push(value); if (history[name].length > 60) history[name].shift(); };
  let running = true;
  async function tick() {
    if (!running) return;
    if (!document.hidden) {
      const m = await pywebview.api.live().catch(() => null);
      if (!running) return;
      if (m) {
        push("cpu", m.cpu); push("memory", m.memory); push("disk", m.disk_read + m.disk_write); push("net", m.net_down + m.net_up);
        cpu.value.textContent = `${Math.round(m.cpu)}%`;
        cpu.side.textContent = m.clock_ghz ? `${m.clock_ghz.toFixed(2)} GHz` : "";
        memory.value.textContent = `${Math.round(m.memory)}%`;
        memory.side.textContent = `${m.memory_used_gb} of ${m.memory_total_gb} GB`;
        disk.value.textContent = size(m.disk_read + m.disk_write);
        disk.side.textContent = `Read ${size(m.disk_read)} · Write ${size(m.disk_write)}`;
        net.value.textContent = size(m.net_down + m.net_up);
        net.side.textContent = `Down ${size(m.net_down)} · Up ${size(m.net_up)}`;
        chart(cpu.canvas, history.cpu, 100); chart(memory.canvas, history.memory, 100);
        chart(disk.canvas, history.disk, 1048576); chart(net.canvas, history.net, 131072);
        const b = m.battery, up = m.uptime, days = Math.floor(up / 86400);
        const charge = !b ? "No battery" : `${b.percent ?? "–"}% · ${b.charging ? "Charging" : b.plugged_in ? "Plugged in" : "On battery"}` +
          (b.rate_w ? ` at ${b.rate_w} W` : "") +
          (b.seconds_left ? ` · about ${Math.floor(b.seconds_left / 3600)} h ${Math.floor(b.seconds_left % 3600 / 60)} min left` : "");
        extra.replaceChildren(row("Battery", charge),
          row("Time since start-up", `${days ? `${days} d ` : ""}${Math.floor(up % 86400 / 3600)} h ${Math.floor(up % 3600 / 60)} min`),
          row("Processes", m.processes?.toLocaleString()), row("Threads", m.threads?.toLocaleString()));
      }
    }
    if (running) setTimeout(tick, 1000);
  }
  requestAnimationFrame(tick);
  state.leave = () => { running = false; };
  return [heading("Live", "Updated every second while this page is open."),
    el("div", { class: "live" }, cpu.card, memory.card, disk.card, net.card), extra];
}

/* --------------------------------------------------------------------- tests */

const stops = [];  // cleanup for whichever tests are running

function test(id, title, text, ...content) {
  const buttons = ["Works", "Problem"].map(word => el("button", { class: "btn small", "aria-pressed": state.verdicts[id]?.result === word,
    onclick: () => {
      state.verdicts[id] = state.verdicts[id]?.result === word ? undefined : { title, result: word };
      buttons.forEach((b, i) => b.setAttribute("aria-pressed", state.verdicts[id]?.result === ["Works", "Problem"][i]));
    } }, word));
  return el("section", { class: "card test" },
    el("header", {}, el("div", {}, el("h2", {}, title), el("p", {}, text)), el("div", { class: "verdict" }, buttons)), ...content);
}

const KEYS = [
  "Escape:Esc F1 F2 F3 F4 F5 F6 F7 F8 F9 F10 F11 F12 PrintScreen:PrtSc Insert:Ins Delete:Del",
  "Backquote:` Digit1:1 Digit2:2 Digit3:3 Digit4:4 Digit5:5 Digit6:6 Digit7:7 Digit8:8 Digit9:9 Digit0:0 Minus:- Equal:= Backspace:Backspace:2 Home PageUp:PgUp",
  "Tab:Tab:1.4 KeyQ:Q KeyW:W KeyE:E KeyR:R KeyT:T KeyY:Y KeyU:U KeyI:I KeyO:O KeyP:P BracketLeft:[ BracketRight:] Backslash:\\:1.6 End PageDown:PgDn",
  "CapsLock:Caps:1.7 KeyA:A KeyS:S KeyD:D KeyF:F KeyG:G KeyH:H KeyJ:J KeyK:K KeyL:L Semicolon:; Quote:' Enter:Enter:2.3 ScrollLock:ScrLk Pause",
  "ShiftLeft:Shift:2.2 KeyZ:Z KeyX:X KeyC:C KeyV:V KeyB:B KeyN:N KeyM:M Comma:, Period:. Slash:/ ShiftRight:Shift:2.2 ArrowUp:↑ NumLock:NumLk",
  "ControlLeft:Ctrl:1.3 MetaLeft:Win:1.2 AltLeft:Alt:1.2 Space:Space:6 AltRight:Alt:1.2 ContextMenu:Menu:1.2 ControlRight:Ctrl:1.3 ArrowLeft:← ArrowDown:↓ ArrowRight:→",
  "Numpad7:Num|7 Numpad8:Num|8 Numpad9:Num|9 Numpad4:Num|4 Numpad5:Num|5 Numpad6:Num|6 Numpad1:Num|1 Numpad2:Num|2 Numpad3:Num|3 Numpad0:Num|0 NumpadDecimal:Num|. NumpadAdd:Num|+ NumpadSubtract:Num|- NumpadMultiply:Num|* NumpadDivide:Num|/ NumpadEnter:Num|↵",
];
function keyboardTest() {
  const map = new Map(), seen = new Set();
  const board = el("div", { class: "keys", tabindex: 0, "aria-label": "Keyboard test. Press keys to light them." }, KEYS.map(line => el("div", {},
    line.split(" ").map(spec => {
      const [code, label = code, width = 1] = spec.split(":");
      const key = el("div", { class: "key", style: `flex-grow:${width}` }, label.replace("|", " "));
      map.set(code, key);
      return key;
    }))));
  const count = el("span", { class: "chip" }, "0 keys pressed"), start = el("button", { class: "btn small primary" }, "Start");
  const mark = event => {
    event.preventDefault(); event.stopPropagation();
    if (!event.code) return;
    map.get(event.code)?.classList.add("seen");
    seen.add(event.code);
    count.textContent = `${seen.size} key${seen.size === 1 ? "" : "s"} pressed`;
  };
  let on = false;
  const set = value => {
    on = value;
    // Print Screen only raises keyup on Windows.
    for (const type of ["keydown", "keyup"]) (on ? addEventListener : removeEventListener)(type, mark, true);
    start.textContent = on ? "Stop" : "Start";
    start.blur();
  };
  start.onclick = () => set(!on);
  stops.push(() => set(false));
  const clear = el("button", { class: "btn small", onclick: e => { seen.clear(); map.forEach(k => k.classList.remove("seen")); count.textContent = "0 keys pressed"; e.currentTarget.blur(); } }, "Clear");
  return test("keyboard", "Keyboard", "Press Start, then every key. Keys that light up are working. Fn is handled inside the keyboard, so Windows cannot see it on its own.",
    el("div", { class: "tools" }, start, clear, count), board);
}
function pointerTest() {
  const pad = el("canvas", { class: "pad" });
  const chips = Object.fromEntries(["Left click", "Right click", "Middle click", "Double click", "Scroll up", "Scroll down"].map(n => [n, el("span", { class: "chip" }, n)]));
  const cover = el("span", { class: "chip" }, "0% covered"), cells = new Set(), columns = 24, rows = 6;
  let last = null;
  const hit = name => chips[name].classList.add("seen");
  const fit = () => { const r = devicePixelRatio; pad.width = pad.clientWidth * r; pad.height = pad.clientHeight * r; pad.getContext("2d").scale(r, r); };
  const reset = () => { cells.clear(); last = null; fit(); cover.textContent = "0% covered"; Object.values(chips).forEach(c => c.classList.remove("seen")); };
  pad.addEventListener("pointermove", e => {
    if (!pad.width || pad.width === 300) fit();
    const g = pad.getContext("2d");
    if (last) { g.strokeStyle = "#ff7a1a"; g.lineWidth = 2.5; g.lineCap = "round"; g.beginPath(); g.moveTo(...last); g.lineTo(e.offsetX, e.offsetY); g.stroke(); }
    last = [e.offsetX, e.offsetY];
    cells.add(`${Math.floor(e.offsetX / pad.clientWidth * columns)},${Math.floor(e.offsetY / pad.clientHeight * rows)}`);
    cover.textContent = `${Math.min(100, Math.round(cells.size / (columns * rows) * 100))}% covered`;
  });
  pad.addEventListener("pointerleave", () => { last = null; });
  pad.addEventListener("pointerdown", e => hit(["Left click", "Middle click", "Right click"][e.button] || "Left click"));
  pad.addEventListener("dblclick", () => hit("Double click"));
  pad.addEventListener("contextmenu", e => e.preventDefault());
  pad.addEventListener("wheel", e => { e.preventDefault(); hit(e.deltaY < 0 ? "Scroll up" : "Scroll down"); }, { passive: false });
  return test("pointer", "Trackpad or mouse", "Draw over the whole area, then click, double-click and scroll in it. Breaks in the line show dead spots.",
    pad, el("div", { class: "tools" }, Object.values(chips), cover, el("button", { class: "btn small", onclick: reset }, "Clear")));
}
function screenTest() {
  const steps = [["#fff", "White: look for dark dots and stains"], ["#000", "Black: look for bright dots and glow at the edges"], ["#f00", "Red"], ["#0f0", "Green"], ["#00f", "Blue"],
    ["#808080", "Grey: look for uneven patches"], ["linear-gradient(90deg,#000,#fff)", "Gradient: look for hard bands"]];
  async function run() {
    const box = $("#screen-test");
    let index = 0, hide;
    const paint = () => {
      const [fill, text] = steps[index];
      const hint = el("p", {}, `${text}. Click for next, Esc to finish.`);
      box.style.background = fill; box.replaceChildren(hint);
      clearTimeout(hide); hide = setTimeout(() => hint.remove(), 2600);
    };
    const finish = () => { clearTimeout(hide); box.hidden = true; box.onclick = null; removeEventListener("keydown", keys, true); pywebview.api.set_fullscreen(false); };
    const next = () => { if (++index < steps.length) paint(); else finish(); };
    const keys = e => { e.preventDefault(); e.stopPropagation(); e.key === "Escape" ? finish() : next(); };
    await pywebview.api.set_fullscreen(true);
    box.hidden = false; box.onclick = next; addEventListener("keydown", keys, true); paint();
  }
  return test("screen", "Screen", "Fills the screen with plain colours to reveal dead pixels, stains and backlight leaks. Move the window to another screen to test that one.",
    el("div", { class: "tools" }, el("button", { class: "btn small primary", onclick: run }, "Start screen test")));
}
function mediaProblem(error, device) {
  return error.name === "NotAllowedError" ? `Access to the ${device} was blocked. Allow it in Windows Settings › Privacy.`
    : error.name === "NotFoundError" ? `No ${device} was found.`
    : error.name === "NotReadableError" ? `Another app is using the ${device}. Close it and try again.` : `The ${device} could not be opened (${error.name}).`;
}
function cameraTest() {
  const video = el("video", { autoplay: true, playsinline: true, muted: true, hidden: true }), info = el("span", { class: "hint" });
  const pick = el("select", { hidden: true, "aria-label": "Camera" }), button = el("button", { class: "btn small primary" }, "Start camera");
  let stream = null;
  const stop = () => { stream?.getTracks().forEach(t => t.stop()); stream = null; video.srcObject = null; video.hidden = true; button.textContent = "Start camera"; info.textContent = ""; };
  async function start(id) {
    stop();
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: id ? { deviceId: { exact: id } } : { width: { ideal: 1920 }, height: { ideal: 1080 } } });
    } catch (error) { info.textContent = mediaProblem(error, "camera"); return; }
    const track = stream.getVideoTracks()[0], actual = track.getSettings();
    video.srcObject = stream; video.hidden = false; button.textContent = "Stop camera";
    info.textContent = `${track.label} · ${actual.width} × ${actual.height}${actual.frameRate ? ` · ${Math.round(actual.frameRate)} fps` : ""}`;
    const all = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "videoinput");
    pick.replaceChildren(...all.map(d => el("option", { value: d.deviceId, selected: d.deviceId === actual.deviceId }, d.label || "Camera")));
    pick.hidden = all.length < 2;
  }
  button.onclick = () => stream ? stop() : start();
  pick.onchange = () => start(pick.value);
  stops.push(stop);
  return test("camera", "Camera", "Shows a live picture. Nothing is recorded or saved.", el("div", { class: "tools" }, button, pick, info), video);
}
function microphoneTest() {
  const level = el("i"), info = el("span", { class: "hint" }), button = el("button", { class: "btn small primary" }, "Record 4 seconds");
  let stream, context;
  const stop = () => { stream?.getTracks().forEach(t => t.stop()); context?.close(); stream = context = null; level.style.width = "0"; };
  button.onclick = async () => {
    button.disabled = true;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
    } catch (error) { info.textContent = mediaProblem(error, "microphone"); button.disabled = false; return; }
    context = new AudioContext();
    const analyser = context.createAnalyser(), samples = new Float32Array(analyser.fftSize);
    context.createMediaStreamSource(stream).connect(analyser);
    let peak = 0;
    const draw = () => {
      if (!context) return;
      analyser.getFloatTimeDomainData(samples);
      const loud = Math.max(...samples.map(Math.abs));
      peak = Math.max(peak, loud);
      level.style.width = `${Math.min(100, loud * 140)}%`;
      requestAnimationFrame(draw);
    };
    draw();
    const recorder = new MediaRecorder(stream), chunks = [], label = stream.getAudioTracks()[0].label;
    info.textContent = `Speak now. Listening on ${label}.`;
    recorder.ondataavailable = e => chunks.push(e.data);
    recorder.onstop = () => {
      stop(); button.disabled = false;
      if (peak < 0.005) { info.textContent = `${label} picked up no sound. Check that it is not muted.`; return; }
      const url = URL.createObjectURL(new Blob(chunks, { type: recorder.mimeType })), audio = new Audio(url);
      info.textContent = "Playing it back. You should hear yourself.";
      audio.onended = () => { URL.revokeObjectURL(url); info.textContent = `${label} picked up sound.`; };
      audio.play();
    };
    recorder.start(); setTimeout(() => recorder.state !== "inactive" && recorder.stop(), 4000);
  };
  stops.push(stop);
  return test("microphone", "Microphone", "Records for four seconds, then plays it back. The recording is not saved.",
    el("div", { class: "tools" }, button, info), el("div", { class: "meter", style: "margin:14px 0 0" }, level));
}
function speakerTest() {
  const info = el("span", { class: "hint" }, "");
  const play = (pan, name) => async () => {
    const context = new AudioContext(), tone = context.createOscillator(), gain = context.createGain(), side = context.createStereoPanner(), t = context.currentTime;
    tone.frequency.value = 520; side.pan.value = pan;
    gain.gain.setValueAtTime(0, t); gain.gain.linearRampToValueAtTime(.35, t + .03); gain.gain.setValueAtTime(.35, t + 1); gain.gain.linearRampToValueAtTime(0, t + 1.1);
    tone.connect(gain).connect(side).connect(context.destination); tone.start(); tone.stop(t + 1.15);
    info.textContent = `Playing: ${name}`;
    tone.onended = () => { context.close(); info.textContent = ""; };
  };
  return test("speakers", "Speakers", "Plays a tone on one side at a time through the current Windows output. Bluetooth speakers with one unit play both sides together.",
    el("div", { class: "tools" }, el("button", { class: "btn small", onclick: play(-1, "left") }, "Left"), el("button", { class: "btn small", onclick: play(1, "right") }, "Right"), el("button", { class: "btn small", onclick: play(0, "both") }, "Both"), info));
}
function tests() {
  state.leave = () => stops.splice(0).forEach(stop => stop());
  return [heading("Hardware tests", "Mark each one Works or Problem and your answer goes into the exported report."),
    keyboardTest(), pointerTest(), screenTest(), cameraTest(), microphoneTest(), speakerTest()];
}

const VIEWS = { overview, live, tests };

/* -------------------------------------------------------------------- search */

function search(text) {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) { show(state.page); return; }
  if (state.leave) { state.leave(); state.leave = null; }
  const found = [];
  for (const page of state.scan.pages) page.sections.forEach((section, index) => {
    for (const [label, value] of section.fields) {
      const haystack = `${page.title} ${section.title} ${label} ${value ?? "not reported"}`.toLowerCase();
      if (words.every(w => haystack.includes(w))) found.push({ page, section, label, value, key: `${page.id}/${index}/${label}` });
    }
  });
  $("#page").replaceChildren(heading(found.length ? `${found.length} result${found.length > 1 ? "s" : ""}` : "No readings match",
    found.length ? "Select one to see it in place." : "Try a part name, a brand or a serial number."),
    found.length ? el("div", { class: "card block" }, found.slice(0, 80).map(f => el("button", { class: "row", onclick: () => { $("#search").value = ""; show(f.page.id, f.key); } },
      el("span", {}, `${f.section.title} · ${f.label}`), el("b", { class: f.value ? null : "none" }, String(f.value ?? "Not reported"))))) : "");
  $("#page").scrollTop = 0;
}

/* ------------------------------------------------------------------ scanning */

function setProgress(percent) { const bar = $("#scan-bar"); if (bar) bar.style.width = `${percent}%`; }
async function scan() {
  if (state.scanning) return;
  state.scanning = true;
  if (state.leave) { state.leave(); state.leave = null; }
  $("#search").value = "";
  document.querySelectorAll("#nav button, #rescan, #export, #search").forEach(b => { b.disabled = true; });
  $("#page").focus();
  $("#page").replaceChildren(el("div", { class: "center" }, el("img", { src: "logo.png", alt: "" }), el("h1", {}, "Reading this computer"),
    el("p", {}, "This takes a few seconds."), el("div", { class: "meter" }, el("i", { id: "scan-bar" }))));
  let result = null;
  try { result = await pywebview.api.scan(); } catch { /* handled below */ }
  state.scanning = false;
  $("#rescan").disabled = false;
  if (!result) {
    $("#page").replaceChildren(el("div", { class: "center" }, el("h1", {}, "The scan did not finish"),
      el("p", {}, "Windows did not answer. Try again, and restart the computer if it keeps happening."), el("button", { class: "btn primary", onclick: scan }, "Scan again")));
    return;
  }
  state.scan = result; state.scroll = {};
  document.querySelectorAll("#nav button, #export, #search").forEach(b => { b.disabled = false; });
  show(state.page);
}

/* ------------------------------------------------------------------- updates */

function updateDialog(title, text, { notes, action, run, busy } = {}) {
  $("#update-title").textContent = title;
  $("#update-text").textContent = text;
  $("#update-notes").hidden = !notes; $("#update-notes").textContent = notes || "";
  const go = $("#update-go"); go.hidden = !action; go.textContent = action || ""; go.onclick = run || null;
  $("#update-close").disabled = !!busy; $("#update-meter").hidden = !busy;
  if (!$("#update-dialog").open) $("#update-dialog").showModal();
}
async function checkUpdate(quiet) {
  if (!quiet) updateDialog("Checking for updates", "Asking GitHub for the latest version.");
  const r = await pywebview.api.check_update();
  $("#update-button .dot").hidden = !(r.ok && r.newer);
  $("#update-button span").textContent = r.ok && r.newer ? `Update to ${r.latest}` : "Check for updates";
  if (quiet) return;
  if (!r.ok) return updateDialog("Could not check for updates", r.message, { action: "Try again", run: () => checkUpdate() });
  if (!r.newer) return updateDialog("CheckMe is up to date", `You have version ${r.current}, the latest one.`);
  const facts = `You have ${r.current}.` + (r.size ? ` The download is ${Math.round(r.size / 1048576)} MB.` : "");
  if (r.can_install) updateDialog(`Version ${r.latest} is available`, `${facts} CheckMe will close, update and open again.`, { notes: r.notes, action: "Update now", run: installUpdate });
  else updateDialog(`Version ${r.latest} is available`, `${facts} This copy was not set up by the installer, so download the new version from the release page.`, { notes: r.notes, action: "Open release page", run: () => pywebview.api.open_link("release") });
}
async function installUpdate() {
  updateDialog("Downloading the update", "Keep CheckMe open. It restarts by itself.", { busy: true });
  $("#update-meter i").style.width = "0";
  const r = await pywebview.api.install_update();
  if (!r.ok) updateDialog("The update was not installed", r.message, { action: "Try again", run: installUpdate });
}
$("#update-dialog").addEventListener("cancel", e => { if ($("#update-close").disabled) e.preventDefault(); });
const setUpdateProgress = percent => { $("#update-meter i").style.width = `${percent}%`; };

/* --------------------------------------------------------------------- setup */

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("#theme-button span").textContent = theme === "dark" ? "Light mode" : "Dark mode";
}
$("#nav").append(...NAV.map(([id, label]) => el("button", { class: "nav-item", "data-page": id, title: label, disabled: true, onclick: () => { $("#search").value = ""; show(id); } }, icon(id), el("span", {}, label))));
$("#theme-button").onclick = () => { const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark"; setTheme(next); pywebview.api.set_theme(next); };
$("#update-button").onclick = () => checkUpdate();
$("#update-close").onclick = () => $("#update-dialog").close();
$("#rescan").onclick = scan;
$("#export").onclick = async () => {
  const r = await pywebview.api.export_report(Object.values(state.verdicts).filter(Boolean));
  if (r.ok) toast("Report saved and opened"); else if (r.message) toast(r.message);
};
$("#search").addEventListener("input", e => state.scan && search(e.target.value));
addEventListener("keydown", e => {
  if ((e.ctrlKey && e.key.toLowerCase() === "k") || (e.key === "/" && !/INPUT|SELECT/.test(document.activeElement.tagName))) { e.preventDefault(); $("#search").focus(); $("#search").select(); }
  if (e.key === "Escape" && document.activeElement === $("#search")) { $("#search").value = ""; $("#search").blur(); if (state.scan) show(state.page); }
});
addEventListener("pywebviewready", async () => {
  const info = await pywebview.api.info();
  $("#version").textContent = `Version ${info.version}`;
  setTheme(info.theme);
  await pywebview.api.ready();
  pywebview.api.set_theme(info.theme);
  await scan();
  checkUpdate(true).catch(() => {});
});
