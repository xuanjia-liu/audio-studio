"use strict";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const form = $("#sheet");
const takesEl = $("#takes");
const statusEl = $("#reel-status");
const countEl = $("#reel-count");
const errorEl = $("#form-error");
const lampLabel = $("#lamp-label");
const bulb = $("#bulb");
const sleepBtn = $("#sleep");
const cutBtn = $("#cut");
const cutLabel = $("#cut-label");
const jobEl = $("#job");
const deckEl = $("#deck");
const toastEl = $("#toast");

const player = new Audio();
player.preload = "auto";
const cards = new Map();        // group key -> card
const peaksCache = new Map();   // name|bytes|mtime -> peaks
const activeByKey = new Map();  // group key -> chosen candidate name
let clips = [];
let groups = [];
let studio = { ffmpeg: true, platform: "darwin" };
let busy = false;
let openKey = null;
let openPanel = null;
let playingName = null;
let exportDialog = null;
let exportFor = null;
let durationTouched = false;
let filterType = "all";
let query = "";
let currentJob = null;
let remixFrom = null;
let toastTimer = 0;
const JOB_KEY = "audio-studio-job";
const DONE_TITLE = {
  Generating: "Ready", Drafting: "Draft ready", "Writing the song": "Song ready", Extending: "Extended", Restyling: "Restyled", Repainting: "Repainted", Exporting: "Exported",
};

function stored(key, fallback) {
  try {
    const value = localStorage.getItem(key);
    return value == null ? fallback : JSON.parse(value);
  } catch {
    return fallback;
  }
}

function store(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* private window or blocked storage: settings just are not remembered */
  }
}

function reduceMotion() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

const EASE = "cubic-bezier(0.16, 1, 0.3, 1)";

/**
 * Show or hide a block with a height-and-fade transition.
 * The element ends in its natural state (no inline sizes), hidden via [hidden].
 */
function reveal(node, show, { duration = 220 } = {}) {
  if (!node) return;
  const visible = !node.hidden;
  if (node._reveal) {
    node._reveal.cancel();
    node._reveal = null;
  } else if (visible === show) {
    return;
  }
  if (reduceMotion() || !node.isConnected || !node.parentElement || node.parentElement.offsetParent === null) {
    node.hidden = !show;
    return;
  }
  node.hidden = false;
  const style = getComputedStyle(node);
  const full = {
    height: `${node.offsetHeight}px`,
    paddingTop: style.paddingTop,
    paddingBottom: style.paddingBottom,
    marginTop: style.marginTop,
    marginBottom: style.marginBottom,
    opacity: 1,
  };
  const none = { height: "0px", paddingTop: "0px", paddingBottom: "0px", marginTop: "0px", marginBottom: "0px", opacity: 0 };
  node.style.overflow = "hidden";
  const animation = node.animate(show ? [none, full] : [full, none], { duration, easing: EASE });
  node._reveal = animation;
  const settle = () => {
    if (node._reveal !== animation) return;
    node._reveal = null;
    node.style.overflow = "";
    node.hidden = !show;
  };
  animation.onfinish = settle;
  // A window that is not on screen may never advance the animation; settle anyway.
  setTimeout(() => {
    if (node._reveal !== animation) return;
    animation.cancel();
    settle();
    animation.dispatchEvent(new Event("finish"));
  }, duration + 150);
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

const STROKE = 'fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"';
const ICONS = {
  play: `<path fill="currentColor" d="M5.2 3.2v9.6l7.4-4.8z"/>`,
  pause: `<path fill="currentColor" d="M4.3 3.2h2.3v9.6H4.3zm5.1 0h2.3v9.6H9.4z"/>`,
  finish: `<path ${STROKE} d="M8 2.6v7M5.4 7.2 8 9.8l2.6-2.6M3.2 12.6h9.6"/>`,
  edit: `<path ${STROKE} d="M9.4 3.1 12.9 6.6 6.2 13.3H2.7V9.8z"/>`,
  save: `<path ${STROKE} d="M8 2.6v7M5.4 7.2 8 9.8l2.6-2.6M3.2 12.6h9.6"/>`,
  extend: `<path ${STROKE} d="M2.4 8h9.2M8.4 4.6 12.2 8 8.4 11.4"/>`,
  restyle: `<path ${STROKE} d="M2.6 5.4h8.2M8 3.1l3.1 2.3L8 7.7M13.4 10.6H5.2M8 8.3 4.9 10.6 8 12.9"/>`,
  repaint: `<path ${STROKE} d="M9.6 2.7 13.3 6.4 6.8 12.9 3.1 9.2z"/><path ${STROKE} d="M6.2 12.2 4.4 13.4"/>`,
  remix: `<path ${STROKE} d="M2.4 4.8h2.2c1.8 0 2.6 1 3.4 3.2s1.6 3.2 3.4 3.2h2.2M11.8 9.6l1.8 1.6-1.8 1.6M2.4 11.2h2.2c1 0 1.6-.3 2.1-.9M9.3 5.7c.5-.6 1.1-.9 2.1-.9h2.2M11.8 3.2l1.8 1.6-1.8 1.6"/>`,
  more: `<circle cx="3.6" cy="8" r="1.15" fill="currentColor"/><circle cx="8" cy="8" r="1.15" fill="currentColor"/><circle cx="12.4" cy="8" r="1.15" fill="currentColor"/>`,
  star: `<path ${STROKE} d="m8 2.4 1.7 3.5 3.8.5-2.8 2.6.7 3.8L8 11l-3.4 1.8.7-3.8-2.8-2.6 3.8-.5z"/>`,
  starFill: `<path fill="currentColor" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" d="m8 2.4 1.7 3.5 3.8.5-2.8 2.6.7 3.8L8 11l-3.4 1.8.7-3.8-2.8-2.6 3.8-.5z"/>`,
  rename: `<path ${STROKE} d="M2.6 12.8h3l7-7-3-3-7 7zM8.4 4l3 3"/>`,
  folder: `<path ${STROKE} d="M2.2 5.6V12h11.6V6.6H7.3L6.1 5.2H2.2v.4z"/>`,
  trash: `<path ${STROKE} d="M2.8 4.4h10.4M6.2 4.4V2.8h3.6v1.6M4.2 4.4l.6 8.8h6.4l.6-8.8M6.8 6.8v4M9.2 6.8v4"/>`,
  keep: `<path ${STROKE} d="M3.2 8.4 6.4 11.6l6.4-7.2"/>`,
  x: `<path fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" d="M4.2 4.2 11.8 11.8M11.8 4.2 4.2 11.8"/>`,
  bookmark: `<path ${STROKE} d="M4.2 2.6h7.6v10.8L8 10.8l-3.8 2.6z"/>`,
  bolt: `<path ${STROKE} d="M9 1.8 3.6 9h4l-.6 5.2L12.4 7h-4z"/>`,
  final: `<path ${STROKE} d="M8 2.2 9.5 6.5 13.8 8 9.5 9.5 8 13.8 6.5 9.5 2.2 8 6.5 6.5z"/>`,
  ear: `<path ${STROKE} d="M4.6 6.4a3.6 3.6 0 1 1 7.2 0c0 2.4-2.4 2.8-2.4 5a2 2 0 0 1-3.6 1.2M7 6.6a1.4 1.4 0 0 1 2.6.6c0 .8-.8 1-.8 1.8"/>`,
  door: `<path ${STROKE} d="M4.2 2.8h6.4v10.4H4.2z"/><circle cx="9" cy="8.2" r="0.7" fill="currentColor" stroke="none"/>`,
  glass: `<path ${STROKE} d="M6.2 2.6h3.6V4.8L11.2 8v5.2H4.8V8L6.2 4.8z"/>`,
  rain: `<path ${STROKE} d="M4.6 3v2.4M8 4.2v2.8M11.4 3v2.4M3.8 9.4c1 1.6 2 1.6 3 0M7.2 11.6c1 1.6 2 1.6 3 0"/>`,
  steps: `<path ${STROKE} d="M3.2 10.4c1.4-2.2 2.8-2.2 3.6 0M8.4 6.2c1.4-2.2 2.8-2.2 3.6 0"/>`,
  latch: `<path ${STROKE} d="M3.2 6.4h9.6v3.4H3.2zM6.4 6.4V4.4h3.2v2"/>`,
  wind: `<path ${STROKE} d="M2.4 5.2h7.2a1.6 1.6 0 1 0-1.1-2.7M2.4 8h9a1.6 1.6 0 1 1-1.1 2.7M2.4 10.8h5"/>`,
  wave: `<path ${STROKE} d="M2 8.2c1.2-1.6 2.4-1.6 3.6 0s2.4 1.6 3.6 0 2.4-1.6 3.6 0"/>`,
  fire: `<path ${STROKE} d="M8 2.4c.6 2.2-1.4 2.8-1.2 4.6a2.8 2.8 0 0 0 5.4.2C12.6 5.2 10 4.2 8 2.4z"/>`,
  creak: `<path ${STROKE} d="M3.4 3h2.2v10H3.4zM5.6 3.4 11.8 5v7.2L5.6 10.8z"/>`,
  shatter: `<path ${STROKE} d="M8 2.4 13 8l-5 5.6L3 8zM8 2.4V13.6M3 8h10"/>`,
  pour: `<path ${STROKE} d="M5 2.8h6M6.2 5.2v2M8 4.4v3.2M9.8 5.2v2M4.8 10.4c.8 1.8 1.8 2.6 3.2 2.6s2.4-.8 3.2-2.6"/>`,
  hit: `<path ${STROKE} d="M8 2.2v3M8 10.8v3M2.2 8h3M10.8 8h3M4.2 4.2l1.8 1.8M10 10l1.8 1.8M11.8 4.2 10 6M6 10l-1.8 1.8"/>`,
  whoosh: `<path ${STROKE} d="M2.2 5c3.4 0 4.6 1.2 7.6 1.2M2.2 8c4.2 0 5.4 1.4 9.6 1.4M3.2 11c3 0 3.8.8 6.2.8"/>`,
  drip: `<path fill="currentColor" d="M8 2.4c2.4 3.2 3.6 4.6 3.6 6.4a3.6 3.6 0 0 1-7.2 0C4.4 7 5.6 5.6 8 2.4z"/>`,
  rustle: `<path ${STROKE} d="M3.2 9.4c2-3.4 3.4-4.8 5-4.8 1.2 2.2.8 4.4-.4 6.4M8 8.2c1.8-2.6 3.2-3.4 5-2.8-.2 2.6-1 4.2-2.6 5.6"/>`,
  wood: `<path ${STROKE} d="M2.8 4.4c2 .8 3.2.8 5.2 0s3.2-.8 5.2 0M2.8 8c2 .8 3.2.8 5.2 0s3.2-.8 5.2 0M2.8 11.6c2 .8 3.2.8 5.2 0s3.2-.8 5.2 0"/>`,
  cloth: `<path ${STROKE} d="M3 4.2h10l-1.4 8.2H4.4zM6.2 4.2 5.4 8.2M9.8 4.2l.8 4"/>`,
  stone: `<path ${STROKE} d="M4.2 6.2 6.4 3.4h3.8l2 2.8 1 4.2-2.2 2.8H5.2L3.2 10z"/>`,
  close: `<circle cx="8" cy="8" r="2.2" ${STROKE}/><path ${STROKE} d="M8 2.8v1.8M8 11.4v1.8M2.8 8h1.8M11.4 8h1.8"/>`,
  room: `<path ${STROKE} d="M3.2 3.6h9.6v8.8H3.2z"/>`,
  hall: `<path ${STROKE} d="M2.4 3.2h11.2L11 12.8H5z"/>`,
  outside: `<circle cx="11.2" cy="4.6" r="1.6" ${STROKE}/><path ${STROKE} d="M2.4 11.6h11.2"/>`,
  cave: `<path ${STROKE} d="M2.4 12.6V8.2C2.4 4.6 4.8 2.8 8 2.8s5.6 1.8 5.6 5.4v4.4"/>`,
};

const STARTERS = [
  { type: "sfx", icon: "fire", kicker: "Sci-fi", title: "Spaceship engine", seconds: 6, prompt: "A deep spaceship engine hum with a slow turbine whine, close and dry." },
  { type: "sfx", icon: "rain", kicker: "Nature", title: "Rain in a tent", seconds: 8, prompt: "Heavy rain heard inside a canvas tent, soft low rumble, close mic." },
  { type: "sfx", icon: "wave", kicker: "Nature", title: "Ocean waves", seconds: 10, prompt: "Ocean waves rolling onto a pebble beach, wide stereo, distant and open." },
  { type: "sfx", icon: "latch", kicker: "Industrial", title: "Mechanical gear", seconds: 5, prompt: "A large mechanical gear turning slowly, metal on metal, dry close mic." },
  { type: "sfx", icon: "whoosh", kicker: "Trailer", title: "Low braam", seconds: 6, prompt: "A low cinematic braam, brass and sub impact, huge reverberant hall." },
  { type: "sfx", icon: "steps", kicker: "Foley", title: "Footsteps on sand", seconds: 4, prompt: "Footsteps on dry sand, steady pace, close mic, outdoor." },
  { type: "sfx", icon: "hit", kicker: "Action", title: "Massive explosion", seconds: 5, prompt: "A massive explosion with debris and a deep rumble, wide and reverberant." },
  { type: "sfx", icon: "glass", kicker: "Interface", title: "Soft chime", seconds: 1.5, prompt: "A short pleasant notification chime, soft glass, close and dry." },
  { type: "music", icon: "wood", kicker: "Music", title: "Lo-fi café", seconds: 20, bpm: 82, prompt: "Lo-fi hip-hop chill track with mellow electric piano, soft vinyl crackle, low-pass filtered drums and soft plucked bass." },
  { type: "instrument", icon: "creak", kicker: "Instrument", title: "Muted guitar", seconds: 12, bpm: 96, prompt: "Solo muted electric guitar, warm jazz tone, gentle comping, dry studio." },
];

const SFX_CHIPS = {
  sound_source: [
    ["door", "Door", "old wooden door"],
    ["glass", "Glass", "glass bottle"],
    ["rain", "Rain", "heavy rain and distant thunder"],
    ["steps", "Steps", "footsteps on a hard floor"],
    ["latch", "Metal", "metal latch"],
    ["wind", "Wind", "wind through leaves"],
    ["wave", "Water", "running water"],
    ["fire", "Fire", "small crackling fire"],
  ],
  sound_action: [
    ["creak", "Creak", "creaking open slowly, then a soft thud"],
    ["shatter", "Break", "shattering on impact, fragments scattering"],
    ["pour", "Pour", "steady downpour with a low rumble rolling across"],
    ["hit", "Hit", "a single hard impact with a short decay"],
    ["whoosh", "Whoosh", "a fast whoosh passing close by"],
    ["drip", "Drip", "slow isolated drips"],
    ["rustle", "Rustle", "soft rustling movement"],
  ],
  sound_material: [
    ["wood", "Wood", "dry aged oak, rusty iron hinges"],
    ["glass", "Glass", "thick glass, sharp bright transient"],
    ["latch", "Metal", "cold hard steel"],
    ["wave", "Water", "dense water, soft low-frequency thunder"],
    ["cloth", "Cloth", "soft cloth, muted transient"],
    ["stone", "Stone", "rough stone, gritty texture"],
  ],
  sound_space: [
    ["close", "Close", "close mic, dry"],
    ["room", "Room", "small room, slight room tone"],
    ["hall", "Hall", "echoing empty hallway, close mic"],
    ["outside", "Outside", "outdoor forest at night, wide stereo"],
    ["cave", "Cave", "large cave, long reverberation"],
  ],
};

const TYPE_LABEL = { music: "Music", instrument: "Instrument", sfx: "Effect", song: "Song", raw: "Raw" };
const PLACEHOLDERS = {
  music: "Describe the track. Genre, instruments, rhythm, mood.",
  instrument: "Describe the instrument. Tone, technique, room.",
  sfx: "Describe a sound. Footsteps, rain, a door, a hit.",
  song: "Describe the song. Genre, mood, instruments, the kind of voice.",
  raw: "The prompt, exactly as the model should read it.",
};
const HINTS = {
  music: "English, one or two sentences. Put the tempo in BPM.",
  instrument: "English. Instrument, technique, tone, room.",
  sfx: "English. Or fill in the sound in Detail settings.",
  song: "Any language. Lyrics go below; leave them empty for an instrumental.",
  raw: "Sent as written, with no type prefix.",
};
const DEFAULT_LENGTH = { music: 20, instrument: 12, sfx: 4, song: 60, raw: 15 };
const SONG_CHARS = 512;
const WORD_LIMIT = 45;
const VOCAL_WORDS = /\b(vocals?|vocalist|singers?|singing|sings?|lyrics?|rap|rapper|rapping|choir|a ?cappella)\b/i;
const NON_ENGLISH = /[぀-ヿ㐀-鿿가-힯Ѐ-ӿ]/;
const SOUND_FIELDS = ["sound_source", "sound_action", "sound_material", "sound_space"];

// ── small helpers ────────────────────────────────────────────────────────────
function icon(name) {
  const holder = document.createElement("span");
  holder.innerHTML = `<svg class="ico" viewBox="0 0 16 16" aria-hidden="true">${ICONS[name]}</svg>`;
  return holder.firstChild;
}

function withIcon(node, name, label) {
  node.replaceChildren(icon(name), el("span", null, label));
  return node;
}

function button(className, glyph, label, { iconOnly = false, title } = {}) {
  const node = el("button", className);
  node.type = "button";
  if (iconOnly) {
    node.append(icon(glyph));
    node.setAttribute("aria-label", label);
    node.title = title || label;
  } else {
    withIcon(node, glyph, label);
    if (title) node.title = title;
  }
  return node;
}

function setTransport(node, playing) {
  node.replaceChildren(icon(playing ? "pause" : "play"));
  node.setAttribute("aria-label", playing ? "Pause" : "Play");
}

async function api(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("The studio is not answering. Is it still running?");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "The studio could not do that.");
  return data;
}

function post(path, body) {
  return api(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function fmtTime(seconds) {
  if (!Number.isFinite(seconds)) return "0:00";
  const whole = Math.max(0, Math.floor(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

function fmtLength(seconds) {
  if (!Number.isFinite(seconds)) return "";
  if (seconds < 60) {
    const rounded = Math.round(seconds * 10) / 10;
    return Number.isInteger(rounded) ? `${rounded}s` : `${rounded.toFixed(1)}s`;
  }
  return fmtTime(Math.round(seconds));
}

function fmtAge(mtime) {
  const seconds = Date.now() / 1000 - mtime;
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  const date = new Date(mtime * 1000);
  if (seconds < 86400 && date.getDate() === new Date().getDate()) {
    return date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  }
  return date.toLocaleDateString([], { month: "short", day: "numeric" });
}

function dayLabel(mtime) {
  const date = new Date(mtime * 1000);
  const today = new Date();
  const start = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((start(today) - start(date)) / 86400000);
  if (days === 0) return "Today";
  if (days === 1) return "Yesterday";
  return date.toLocaleDateString([], { weekday: days < 7 ? "long" : undefined, month: "long", day: "numeric" });
}

function setStatus(text) {
  statusEl.textContent = text || "";
}

// ── clips and groups ─────────────────────────────────────────────────────────
function prettyName(name) {
  const stem = name
    .replace(/\.[^.]+$/, "")
    .replace(/^\d{8}-\d{6}_/, "")
    .replace(/(_proc|_export)?(_v\d+)?(_\d+)?$/, "")
    .replace(/_\d{6,}$/, "")
    .replace(/[_]+/g, " ")
    .trim();
  return stem ? stem[0].toUpperCase() + stem.slice(1) : "Untitled";
}

function clipPrompt(clip) {
  const meta = clip.meta || {};
  let prompt = (meta.prompt || "").trim();
  if (!prompt && meta.prompt_used) {
    prompt = meta.prompt_used.replace(/^TrackType:[^,]*,\s*(VocalType:[^,]*,\s*)?/, "").trim();
  }
  return prompt;
}

function clipLabel(clip) {
  const meta = clip.meta || {};
  if (meta.title) return meta.title;
  const prompt = clipPrompt(clip);
  const words = prompt.replace(/[._]+/g, " ").trim().split(/\s+/).filter(Boolean);
  if (!words.length) return prettyName(clip.name);
  const short = words.slice(0, 6).join(" ");
  return short.length > 48 ? `${short.slice(0, 48).trim()}…` : short;
}

function clipType(clip) {
  return (clip.meta || {}).audio_type || (clip.remix || {}).audio_type || null;
}

function isDraft(clip) {
  return /^sm-/.test(String((clip.meta || {}).model || ""));
}

function modelOf(label) {
  return String(label || "").split(" + ")[0] || null;
}

function kindLabel(clip) {
  const base = baseKindLabel(clip);
  return isDraft(clip) ? `${base} · Draft` : base;
}

function baseKindLabel(clip) {
  const kind = (clip.meta || {}).kind || "";
  if (kind === "import") return "Imported";
  if (kind === "edit:continue") return "Extended";
  if (kind === "edit:variation") return "Restyled";
  if (kind === "edit:inpaint") return "Repainted";
  if (kind === "process") return `Export · ${clip.name.split(".").pop().toUpperCase()}`;
  const type = clipType(clip);
  if (type) return TYPE_LABEL[type] || type;
  return clip.name.split(".").pop().toUpperCase();
}

function groupKey(clip) {
  const meta = clip.meta || {};
  if (meta.batch) return `b:${meta.batch}`;
  if ((meta.variations || 1) > 1 && meta.candidate && Number.isFinite(meta.seed)) {
    const stem = clip.name.replace(/_v\d+(_\d+)?(?=\.\w+$)/, "");
    return `s:${stem}|${meta.seed - (meta.candidate - 1)}`;
  }
  return `f:${clip.name}`;
}

function buildGroups(list) {
  const byKey = new Map();
  for (const clip of list) {
    const key = groupKey(clip);
    if (!byKey.has(key)) byKey.set(key, { key, clips: [] });
    byKey.get(key).clips.push(clip);
  }
  const out = [...byKey.values()];
  for (const group of out) {
    group.clips.sort((a, b) => ((a.meta || {}).candidate || 0) - ((b.meta || {}).candidate || 0)
      || a.name.localeCompare(b.name));
    group.mtime = Math.max(...group.clips.map((clip) => clip.mtime));
    const wanted = activeByKey.get(group.key);
    group.active = group.clips.find((clip) => clip.name === wanted)
      || group.clips.find((clip) => (clip.meta || {}).starred)
      || group.clips[0];
    activeByKey.set(group.key, group.active.name);
  }
  out.sort((a, b) => b.mtime - a.mtime);
  return out;
}

function groupMatches(group) {
  if (filterType === "starred" && !group.clips.some((clip) => (clip.meta || {}).starred)) return false;
  if (["music", "instrument", "sfx", "song"].includes(filterType)
      && !group.clips.some((clip) => clipType(clip) === filterType)) return false;
  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const hay = group.clips.map((clip) => [
    clip.name, (clip.meta || {}).title, clipPrompt(clip), kindLabel(clip),
    ...Object.values(((clip.remix || {}).sound_fields) || {}),
  ].join(" ")).join(" ").toLowerCase();
  return words.every((word) => hay.includes(word));
}

function findGroupOf(name) {
  return groups.find((group) => group.clips.some((clip) => clip.name === name)) || null;
}

function peaksKey(clip) {
  return `${clip.name}|${clip.bytes}|${clip.mtime}`;
}

// ── waveform ─────────────────────────────────────────────────────────────────
function bucketPeaks(peaks, count) {
  if (peaks.length === count) return peaks;
  const out = new Array(count);
  for (let index = 0; index < count; index++) {
    const start = Math.floor(index * peaks.length / count);
    const end = Math.max(start + 1, Math.floor((index + 1) * peaks.length / count));
    let max = 0;
    for (let cursor = start; cursor < end; cursor++) max = Math.max(max, peaks[cursor] || 0);
    out[index] = max;
  }
  return out;
}

// Read on every draw: the theme can change under the page (system appearance,
// a WebView that follows the app), and a stale color can vanish on the new background.
function readPalette() {
  const styles = getComputedStyle(document.documentElement);
  return {
    ink: styles.getPropertyValue("--wave").trim() || "#3a4452",
    signal: styles.getPropertyValue("--signal").trim() || "#c44738",
  };
}

function drawWave(canvas, peaks, progress, span) {
  const palette = readPalette();
  const dpr = window.devicePixelRatio || 1;
  const width = canvas.clientWidth || 300;
  const height = canvas.clientHeight || 40;
  const bitmapW = Math.round(width * dpr);
  const bitmapH = Math.round(height * dpr);
  if (canvas.width !== bitmapW || canvas.height !== bitmapH) {
    canvas.width = bitmapW;
    canvas.height = bitmapH;
  }
  const pen = canvas.getContext("2d");
  pen.setTransform(dpr, 0, 0, dpr, 0, 0);
  pen.clearRect(0, 0, width, height);
  if (width < 8) return;
  const count = Math.max(24, Math.min(120, Math.floor(width / 5)));
  const step = width / count;
  const mid = height / 2;
  if (!peaks.length) {
    pen.fillStyle = palette.ink;
    pen.globalAlpha = 0.18;
    pen.fillRect(0, mid - 0.5, width, 1);
    pen.globalAlpha = 1;
    return;
  }
  const samples = bucketPeaks(peaks, count);
  const line = Math.min(3, Math.max(1.6, step * 0.5));
  const reach = (height - line) / 2;
  pen.lineCap = "round";
  pen.lineWidth = line;
  samples.forEach((peak, index) => {
    const amp = Math.max(0, Math.min(1, peak));
    const bar = Math.max(0.6, amp * reach);
    const x = (index + 0.5) * step;
    const ratio = x / width;
    const played = progress > 0 && ratio <= progress;
    const inSpan = !span || (ratio >= Math.min(span.start, span.end) && ratio <= Math.max(span.start, span.end));
    pen.strokeStyle = played ? palette.signal : palette.ink;
    let alpha = inSpan || played ? 1 : 0.25;
    if (amp < 0.04 && !played) alpha *= 0.45;
    pen.globalAlpha = alpha;
    pen.beginPath();
    pen.moveTo(x, mid - bar);
    pen.lineTo(x, mid + bar);
    pen.stroke();
  });
  pen.globalAlpha = 1;
}

function cardProgress(card) {
  if (playingName !== card.group.active.name || !player.duration) return 0;
  return player.currentTime / player.duration;
}

function drawCard(card) {
  drawWave(card.canvas, card.peaks, cardProgress(card), card.span);
  const active = card.group.active;
  const loaded = playingName === active.name;
  card.lenEl.textContent = loaded && player.currentTime > 0
    ? `${fmtTime(player.currentTime)} / ${fmtLength(active.seconds)}`
    : fmtLength(active.seconds);
  card.hit.setAttribute("aria-valuenow", String(Math.round(cardProgress(card) * 100)));
}

function redrawAll() {
  for (const card of cards.values()) drawCard(card);
}

function loadPeaks(card) {
  const clip = card.group.active;
  const key = peaksKey(clip);
  const cached = peaksCache.get(key);
  if (cached) {
    card.peaks = cached;
    drawCard(card);
    return;
  }
  card.peaks = [];
  drawCard(card);
  api(`/api/peaks/${encodeURIComponent(clip.name)}`).then((data) => {
    peaksCache.set(key, data.peaks || []);
    if (card.group.active.name !== clip.name) return;
    card.peaks = data.peaks || [];
    drawCard(card);
  }).catch(() => { /* the flat line stays */ });
}

const peekObserver = "IntersectionObserver" in window
  ? new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      peekObserver.unobserve(entry.target);
      const card = cards.get(entry.target.dataset.key);
      if (card) loadPeaks(card);
    }
  }, { root: takesEl, rootMargin: "300px 0px" })
  : null;

// ── reel ─────────────────────────────────────────────────────────────────────
function renderIdeas(target, { compact = false } = {}) {
  const wrap = el("div", compact ? "ideas-compact" : "ideas-empty");
  if (!compact) {
    wrap.append(
      el("h2", "empty-title", "Nothing on the reel yet"),
      el("p", "empty-text", "Describe a sound on the right, or start from one of these."),
    );
  }
  const board = el("div", "ideas");
  for (const item of STARTERS) {
    const node = el("button", "idea");
    node.type = "button";
    node.append(icon(item.icon));
    const text = el("span", "idea-copy");
    text.append(el("span", "idea-kicker", item.kicker), el("span", "idea-title", item.title));
    node.append(text);
    node.addEventListener("click", () => {
      applyStarter(item);
      closeIdeas();
    });
    board.append(node);
  }
  wrap.append(board);
  target.append(wrap);
}

function updateCount(shown, total) {
  if (!total) countEl.textContent = "";
  else if (shown === total) countEl.textContent = total === 1 ? "1 take" : `${total} takes`;
  else countEl.textContent = `${shown} of ${total}`;
}

function renderReel(fresh) {
  const keep = playingName && clips.some((clip) => clip.name === playingName) ? playingName : null;
  if (!keep) stopPlayer();
  if (peekObserver) peekObserver.disconnect();
  cards.clear();
  takesEl.replaceChildren();
  paintStarterChips();
  if (!clips.length) {
    updateCount(0, 0);
    renderIdeas(takesEl);
    paintDeck();
    return;
  }
  const shown = groups.filter(groupMatches);
  updateCount(shown.length, groups.length);
  if (!shown.length) {
    const empty = el("div", "no-match");
    empty.append(el("p", null, query ? `No takes match “${query.trim()}”.` : "No takes here yet."));
    const reset = el("button", "quiet", "Show all takes");
    reset.type = "button";
    reset.addEventListener("click", () => {
      $("#search").value = "";
      query = "";
      setFilter("all");
    });
    empty.append(reset);
    takesEl.append(empty);
    paintDeck();
    return;
  }
  let day = null;
  let list = null;
  for (const group of shown) {
    const label = dayLabel(group.mtime);
    if (label !== day) {
      day = label;
      const section = el("section", "day");
      const heading = el("h2", "day-label", label);
      list = el("div", "day-takes");
      section.append(heading, list);
      takesEl.append(section);
    }
    const card = buildCard(group);
    if (fresh && group.clips.some((clip) => fresh.has(clip.name))) card.article.classList.add("is-fresh");
    list.append(card.article);
    cards.set(group.key, card);
    if (peekObserver) peekObserver.observe(card.article);
    else loadPeaks(card);
  }
  if (openKey && !cards.has(openKey)) openKey = null;
  if (openKey) cards.get(openKey).article.classList.add("is-open");
  syncPlaying();
  const freshEl = $(".take.is-fresh", takesEl);
  if (freshEl) {
    freshEl.scrollIntoView({ block: "nearest", behavior: reduceMotion() ? "auto" : "smooth" });
    setTimeout(() => freshEl.classList.remove("is-fresh"), 2600);
  }
}

function buildCard(group) {
  const article = el("article", "take");
  article.dataset.key = group.key;
  const card = { group, article, peaks: [], span: null, onSpan: null };

  const line = el("div", "take-line");
  const playBtn = el("button", "take-play");
  playBtn.type = "button";
  setTransport(playBtn, false);

  const copy = el("div", "take-copy");
  const titleRow = el("div", "take-title-row");
  const titleBtn = el("button", "take-open");
  titleBtn.type = "button";
  const kindEl = el("span", "take-kind");
  const starBtn = button("take-star", "star", "Star", { iconOnly: true });
  starBtn.setAttribute("aria-pressed", "false");
  titleRow.append(titleBtn, kindEl, starBtn);
  const promptEl = el("p", "take-prompt");
  copy.append(titleRow, promptEl);

  let swatches = null;
  if (group.clips.length > 1) {
    swatches = el("div", "swatches");
    swatches.setAttribute("role", "group");
    swatches.setAttribute("aria-label", "Takes from this request");
    group.clips.forEach((clip, index) => {
      const swatch = el("button", "swatch", String.fromCharCode(65 + index));
      swatch.type = "button";
      swatch.dataset.name = clip.name;
      swatch.title = `Take ${String.fromCharCode(65 + index)} (${index + 1}) · seed ${(clip.meta || {}).seed ?? "?"}`;
      swatch.addEventListener("click", () => setActive(card, clip));
      swatches.append(swatch);
    });
    copy.append(swatches);
  }

  const wave = el("div", "wave");
  const hit = el("div", "wave-hit");
  hit.tabIndex = 0;
  hit.setAttribute("role", "slider");
  hit.setAttribute("aria-valuemin", "0");
  hit.setAttribute("aria-valuemax", "100");
  const canvas = document.createElement("canvas");
  hit.append(canvas);
  const handles = el("div", "span-handles");
  handles.hidden = true;
  for (const edge of ["start", "end"]) {
    const handle = el("button", "span-handle");
    handle.type = "button";
    handle.dataset.edge = edge;
    handle.setAttribute("aria-label", edge === "start" ? "Span start" : "Span end");
    handle.addEventListener("pointerdown", (event) => beginSpanDrag(event, card, edge, handle));
    handle.addEventListener("click", (event) => event.stopPropagation());
    handle.addEventListener("keydown", (event) => nudgeSpan(event, card, edge));
    handles.append(handle);
  }
  wave.append(hit, handles);

  const tools = el("div", "take-tools");
  const meta = el("p", "take-meta");
  const lenEl = el("span", "take-len");
  const ageEl = el("span", "take-age");
  meta.append(lenEl, ageEl);
  const actions = el("div", "take-actions");
  const remixBtn = button("act", "remix", "Remix", { title: "Load these settings into the composer" });
  const finalBtn = button("act act-final", "final", "Make final", { title: "Make this on the full model" });
  finalBtn.setAttribute("aria-haspopup", "menu");
  const exportBtn = button("act", "finish", "Export");
  const editBtn = button("act", "edit", "Edit");
  editBtn.setAttribute("aria-expanded", "false");
  const moreBtn = button("act act-more", "more", "More", { iconOnly: true });
  moreBtn.setAttribute("aria-haspopup", "menu");
  actions.append(finalBtn, remixBtn, exportBtn, editBtn, moreBtn);
  tools.append(meta, actions);

  const editBar = el("div", "edit-bar");
  editBar.hidden = true;
  const seg = el("div", "seg");
  seg.setAttribute("role", "group");
  seg.setAttribute("aria-label", "Edit");
  for (const [mode, label, glyph] of [["continue", "Extend", "extend"], ["variation", "Restyle", "restyle"], ["inpaint", "Repaint", "repaint"]]) {
    const node = button(null, glyph, label);
    node.dataset.mode = mode;
    node.setAttribute("aria-pressed", "false");
    seg.append(node);
  }
  const close = button("edit-close", "x", "Close edit", { iconOnly: true });
  editBar.append(seg, close);

  line.append(playBtn, copy, tools, wave, editBar);
  const body = el("div", "take-body");
  body.hidden = true;
  const panel = el("div", "panel");
  body.append(panel);
  article.append(line, body);

  Object.assign(card, {
    line, playBtn, titleBtn, kindEl, starBtn, promptEl, swatches, wave, hit, canvas, handles,
    lenEl, ageEl, remixBtn, finalBtn, exportBtn, editBtn, moreBtn, editBar, seg, body, panel,
  });
  paintCard(card);

  const toggle = () => {
    openCard(card.group.key);
    togglePlay(card);
  };
  playBtn.addEventListener("click", toggle);
  titleBtn.addEventListener("click", toggle);
  titleBtn.addEventListener("dblclick", (event) => {
    event.preventDefault();
    beginRename(card);
  });
  starBtn.addEventListener("click", () => toggleStar(card));
  hit.addEventListener("click", (event) => {
    openCard(card.group.key);
    const ratio = hit.clientWidth ? event.offsetX / hit.clientWidth : 0;
    const active = card.group.active;
    if (playingName === active.name && player.duration) player.currentTime = ratio * player.duration;
    else playClip(active, { ratio });
  });
  hit.addEventListener("keydown", (event) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    if (playingName !== card.group.active.name || !player.duration) return;
    const delta = (event.shiftKey ? 0.5 : 2) * (event.key === "ArrowRight" ? 1 : -1);
    player.currentTime = Math.min(player.duration, Math.max(0, player.currentTime + delta));
  });
  remixBtn.addEventListener("click", () => applyRemix(card.group.active));
  finalBtn.addEventListener("click", () => openFinalMenu(card));
  exportBtn.addEventListener("click", () => openExport(card.group.active));
  editBtn.addEventListener("click", () => {
    if (editBar.hidden) openEditBar(card);
    else closeEdit(card);
  });
  moreBtn.addEventListener("click", () => openMoreMenu(card));
  close.addEventListener("click", () => closeEdit(card));
  seg.addEventListener("click", (event) => {
    const node = event.target.closest("button");
    if (!node || !node.dataset.mode) return;
    togglePanel(card, node.dataset.mode);
  });
  article.addEventListener("focusin", () => {
    if (openKey !== card.group.key) openCard(card.group.key, { scroll: false });
  });
  return card;
}

function paintCard(card) {
  const clip = card.group.active;
  const meta = clip.meta || {};
  const title = clipLabel(clip);
  const prompt = clipPrompt(clip);
  card.titleBtn.textContent = title;
  card.titleBtn.title = `${title} · ${clip.name}`;
  card.kindEl.textContent = kindLabel(clip);
  card.promptEl.textContent = prompt && prompt !== title ? prompt : "";
  card.promptEl.hidden = !card.promptEl.textContent;
  card.promptEl.title = prompt;
  const starred = Boolean(meta.starred);
  card.starBtn.replaceChildren(icon(starred ? "starFill" : "star"));
  card.starBtn.setAttribute("aria-pressed", String(starred));
  card.starBtn.setAttribute("aria-label", starred ? "Unstar" : "Star");
  card.starBtn.title = starred ? "Starred" : "Star this take";
  card.article.classList.toggle("is-starred", starred);
  card.ageEl.textContent = fmtAge(clip.mtime);
  card.ageEl.title = new Date(clip.mtime * 1000).toLocaleString();
  card.remixBtn.hidden = !clip.remix;
  card.finalBtn.hidden = !(isDraft(clip) && clip.remix);
  card.hit.setAttribute("aria-label", `Playhead for ${title}`);
  if (card.swatches) {
    for (const swatch of card.swatches.children) {
      const on = swatch.dataset.name === clip.name;
      const other = card.group.clips.find((item) => item.name === swatch.dataset.name);
      swatch.classList.toggle("is-on", on);
      swatch.classList.toggle("is-starred", Boolean(other && (other.meta || {}).starred));
      swatch.setAttribute("aria-pressed", String(on));
    }
  }
  drawCard(card);
}

function setActive(card, clip) {
  if (card.group.active.name === clip.name) return;
  const loaded = card.group.clips.some((item) => item.name === playingName);
  const ratio = loaded && player.duration ? player.currentTime / player.duration : 0;
  const resume = loaded && !player.paused;
  closeEdit(card);
  card.group.active = clip;
  activeByKey.set(card.group.key, clip.name);
  paintCard(card);
  loadPeaks(card);
  if (loaded) playClip(clip, { ratio, paused: !resume });
}

function openCard(key, { scroll = true } = {}) {
  openKey = key;
  for (const [cardKey, card] of cards) card.article.classList.toggle("is-open", cardKey === key);
  if (scroll && cards.has(key)) {
    cards.get(key).article.scrollIntoView({ block: "nearest", behavior: reduceMotion() ? "auto" : "smooth" });
  }
}

function visibleCards() {
  return [...cards.values()];
}

function moveOpen(delta) {
  const list = visibleCards();
  if (!list.length) return;
  const index = list.findIndex((card) => card.group.key === openKey);
  const next = list[Math.max(0, Math.min(list.length - 1, index < 0 ? 0 : index + delta))];
  openCard(next.group.key);
  next.playBtn.focus({ preventScroll: true });
}

// ── playback ─────────────────────────────────────────────────────────────────
function playClip(clip, { ratio = 0, paused = false } = {}) {
  playingName = clip.name;
  player.src = `/media/${encodeURIComponent(clip.name)}`;
  player.loop = $("#deck-loop").getAttribute("aria-pressed") === "true";
  if (ratio > 0) {
    player.addEventListener("loadedmetadata", () => {
      if (player.duration) player.currentTime = Math.min(player.duration - 0.05, ratio * player.duration);
    }, { once: true });
  }
  if (!paused) {
    player.play().catch(() => syncPlaying());
  }
  syncPlaying();
}

function togglePlay(card) {
  const active = card.group.active;
  if (playingName === active.name) {
    if (player.paused) player.play().catch(() => syncPlaying());
    else player.pause();
  } else {
    playClip(active);
  }
}

function stopPlayer() {
  player.pause();
  player.removeAttribute("src");
  player.load();
  playingName = null;
  syncPlaying();
}

function syncPlaying() {
  for (const card of cards.values()) {
    const playing = playingName === card.group.active.name && !player.paused;
    card.article.classList.toggle("is-playing", playing);
    setTransport(card.playBtn, playing);
    drawCard(card);
  }
  paintDeck();
}

function paintDeck() {
  const group = playingName ? findGroupOf(playingName) : null;
  deckEl.hidden = !group;
  if (!group) return;
  const clip = group.clips.find((item) => item.name === playingName);
  setTransport($("#deck-play"), !player.paused);
  const index = group.clips.indexOf(clip);
  $("#deck-title").textContent = group.clips.length > 1
    ? `${clipLabel(clip)} · ${String.fromCharCode(65 + index)}`
    : clipLabel(clip);
  $("#deck-time").textContent = `${fmtTime(player.currentTime)} / ${fmtTime(player.duration || clip.seconds)}`;
}

function setLoop(on) {
  const node = $("#deck-loop");
  node.setAttribute("aria-pressed", String(on));
  node.classList.toggle("is-on", on);
  player.loop = on;
  store("audio-studio-loop", on);
}

// ── menus, toast, rename ─────────────────────────────────────────────────────
let openMenuEl = null;

function closeMenu() {
  if (!openMenuEl) return;
  const { menu, anchor } = openMenuEl;
  openMenuEl = null;
  menu.remove();
  anchor.setAttribute("aria-expanded", "false");
}

function openMenu(anchor, items) {
  if (openMenuEl && openMenuEl.anchor === anchor) {
    closeMenu();
    return;
  }
  closeMenu();
  const menu = el("div", "menu");
  menu.setAttribute("role", "menu");
  for (const item of items) {
    if (item === "-") {
      menu.append(el("div", "menu-sep"));
      continue;
    }
    const node = button(`menu-item${item.danger ? " is-danger" : ""}`, item.icon, item.label);
    node.setAttribute("role", "menuitem");
    node.tabIndex = -1;
    if (item.hint) node.append(el("kbd", "menu-hint", item.hint));
    node.addEventListener("click", () => {
      closeMenu();
      item.run();
    });
    menu.append(node);
  }
  document.body.append(menu);
  const box = anchor.getBoundingClientRect();
  const width = menu.offsetWidth;
  const height = menu.offsetHeight;
  const left = Math.max(8, Math.min(window.innerWidth - width - 8, box.right - width));
  const below = box.bottom + 6 + height < window.innerHeight - 8;
  menu.style.left = `${left}px`;
  menu.style.top = `${below ? box.bottom + 6 : Math.max(8, box.top - height - 6)}px`;
  anchor.setAttribute("aria-expanded", "true");
  openMenuEl = { menu, anchor };
  const first = $(".menu-item", menu);
  if (first) first.focus();
  menu.addEventListener("keydown", (event) => {
    const list = $$(".menu-item", menu);
    const index = list.indexOf(document.activeElement);
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const next = list[(index + (event.key === "ArrowDown" ? 1 : -1) + list.length) % list.length];
      next.focus();
    } else if (event.key === "Escape" || event.key === "Tab") {
      event.preventDefault();
      closeMenu();
      anchor.focus();
    }
  });
}

function openMoreMenu(card) {
  const group = card.group;
  const clip = group.active;
  const starred = Boolean((clip.meta || {}).starred);
  const many = group.clips.length > 1;
  const letter = String.fromCharCode(65 + group.clips.indexOf(clip));
  const finder = studio.platform === "darwin" ? "Show in Finder" : "Show in folder";
  const items = [
    { icon: "rename", label: "Rename", run: () => beginRename(card) },
    { icon: starred ? "starFill" : "star", label: starred ? "Unstar" : "Star", run: () => toggleStar(card) },
    ...(clip.remix ? [{ icon: "bookmark", label: "Save prompt…", run: () => openSaveDialog(recipeEntry(clip.remix, clipLabel(clip)), { seedOn: true }) }] : []),
    { icon: "save", label: "Save a copy", run: () => saveCopy(clip) },
    { icon: "folder", label: finder, run: () => post("/api/reveal", { name: clip.name }).catch((e) => showToast(e.message)) },
    "-",
  ];
  if (many) {
    items.push({ icon: "keep", label: `Keep only ${letter}`, run: () => keepOnly(group, clip) });
    items.push({ icon: "trash", label: `Move ${letter} to Trash`, danger: true, run: () => trashNames([clip.name], `${clipLabel(clip)} ${letter} moved to Trash`) });
  } else {
    items.push({ icon: "trash", label: "Move to Trash", danger: true, run: () => trashNames([clip.name], `${clipLabel(clip)} moved to Trash`) });
  }
  openMenu(card.moreBtn, items);
}

function saveCopy(clip) {
  const link = document.createElement("a");
  link.href = `/media/${encodeURIComponent(clip.name)}`;
  link.download = clip.name;
  document.body.append(link);
  link.click();
  link.remove();
}

function showToast(text, action) {
  clearTimeout(toastTimer);
  $("#toast-text").textContent = text;
  const actionBtn = $("#toast-action");
  actionBtn.hidden = !action;
  actionBtn.onclick = null;
  if (action) {
    actionBtn.textContent = action.label;
    actionBtn.onclick = async () => {
      hideToast();
      try {
        await action.run();
      } catch (error) {
        showToast(error.message);
      }
    };
  }
  toastEl.hidden = false;
  toastTimer = setTimeout(hideToast, action ? 8000 : 4500);
}

function hideToast() {
  clearTimeout(toastTimer);
  toastEl.hidden = true;
}

async function trashNames(names, message) {
  try {
    const result = await post("/api/trash", { names });
    if (names.includes(playingName)) stopPlayer();
    await loadLibrary();
    showToast(message, {
      label: "Undo",
      run: async () => {
        await post("/api/restore", { token: result.token });
        await loadLibrary(new Set(names));
      },
    });
  } catch (error) {
    showToast(error.message);
  }
}

function keepOnly(group, clip) {
  const others = group.clips.filter((item) => item.name !== clip.name).map((item) => item.name);
  const letter = String.fromCharCode(65 + group.clips.indexOf(clip));
  trashNames(others, `Kept ${letter}. ${others.length} other ${others.length === 1 ? "take" : "takes"} moved to Trash`);
}

async function toggleStar(card) {
  const clip = card.group.active;
  const next = !(clip.meta || {}).starred;
  try {
    const result = await post(`/api/clips/${encodeURIComponent(clip.name)}`, { starred: next });
    clip.meta = { ...(clip.meta || {}), ...result.meta };
    paintCard(card);
    if (filterType === "starred" && !next) renderReel();
  } catch (error) {
    showToast(error.message);
  }
}

function beginRename(card) {
  const clip = card.group.active;
  const input = el("input", "rename");
  input.type = "text";
  input.maxLength = 80;
  input.value = (clip.meta || {}).title || clipLabel(clip);
  input.setAttribute("aria-label", "Take name");
  card.titleBtn.replaceWith(input);
  input.focus();
  input.select();
  let done = false;
  const finish = async (save) => {
    if (done) return;
    done = true;
    const title = input.value.trim();
    input.replaceWith(card.titleBtn);
    if (!save || title === clipLabel(clip)) return;
    try {
      // One name for every take from the request, so the group reads as one.
      for (const item of card.group.clips) {
        const result = await post(`/api/clips/${encodeURIComponent(item.name)}`, { title });
        item.meta = { ...(item.meta || {}), ...result.meta, title: result.meta.title ?? null };
      }
      paintCard(card);
      paintDeck();
    } catch (error) {
      showToast(error.message);
    }
  };
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      finish(true);
    } else if (event.key === "Escape") {
      event.preventDefault();
      finish(false);
    }
    event.stopPropagation();
  });
  input.addEventListener("blur", () => finish(true));
}

// ── edit panels ──────────────────────────────────────────────────────────────
function markMode(card, mode) {
  for (const node of card.seg.children) {
    const on = node.dataset.mode === mode;
    node.classList.toggle("is-on", on);
    node.setAttribute("aria-pressed", String(on));
  }
}

function openEditBar(card) {
  for (const other of cards.values()) {
    if (other !== card && !other.editBar.hidden) closeEdit(other);
  }
  card.editBar.hidden = false;
  card.editBtn.classList.add("is-on");
  card.editBtn.setAttribute("aria-expanded", "true");
  openCard(card.group.key, { scroll: false });
}

function closeEdit(card) {
  card.editBar.hidden = true;
  card.editBtn.classList.remove("is-on");
  card.editBtn.setAttribute("aria-expanded", "false");
  card.panel.replaceChildren();
  card.body.hidden = true;
  if (openPanel && openPanel.startsWith(`${card.group.key}:`)) openPanel = null;
  markMode(card, null);
  clearSpan(card);
}

function togglePanel(card, mode) {
  const id = `${card.group.key}:${mode}`;
  if (openPanel === id) {
    card.panel.replaceChildren();
    card.body.hidden = true;
    openPanel = null;
    markMode(card, null);
    clearSpan(card);
    return;
  }
  for (const other of cards.values()) {
    if (other !== card && !other.body.hidden) closeEdit(other);
  }
  clearSpan(card);
  const wasOpen = !card.body.hidden;
  card.panel.replaceChildren();
  if (!wasOpen) reveal(card.body, true);
  openPanel = id;
  markMode(card, mode);
  if (mode === "continue") buildExtend(card);
  else if (mode === "variation") buildRestyle(card);
  else buildRepaint(card);
  const first = $("input, textarea", card.panel);
  if (first) first.focus({ preventScroll: true });
}

function setSpan(card, start, end, seconds) {
  const length = seconds || card.group.active.seconds || 1;
  let from = Number(start) / length;
  let to = Number(end) / length;
  if (!Number.isFinite(from)) from = 0;
  if (!Number.isFinite(to)) to = 0;
  if (to < from) [from, to] = [to, from];
  card.span = { start: Math.max(0, Math.min(1, from)), end: Math.max(0, Math.min(1, to)) };
  placeHandles(card);
  drawCard(card);
}

function placeHandles(card) {
  if (!card.span) {
    card.handles.hidden = true;
    return;
  }
  card.handles.hidden = false;
  for (const edge of ["start", "end"]) {
    $(`[data-edge="${edge}"]`, card.handles).style.left = `${card.span[edge] * 100}%`;
  }
}

function clearSpan(card) {
  card.onSpan = null;
  if (!card.span) return;
  card.span = null;
  placeHandles(card);
  drawCard(card);
}

function beginSpanDrag(event, card, edge, handle) {
  if (!card.onSpan) return;
  event.preventDefault();
  event.stopPropagation();
  try { handle.setPointerCapture(event.pointerId); } catch { /* synthetic events */ }
  const seconds = card.group.active.seconds || 0;
  const move = (ev) => {
    const rect = card.wave.getBoundingClientRect();
    const ratio = rect.width ? (ev.clientX - rect.left) / rect.width : 0;
    card.onSpan(edge, Math.min(1, Math.max(0, ratio)) * seconds);
  };
  const finish = (ev) => {
    handle.removeEventListener("pointermove", move);
    handle.removeEventListener("pointerup", finish);
    handle.removeEventListener("pointercancel", finish);
    move(ev);
  };
  handle.addEventListener("pointermove", move);
  handle.addEventListener("pointerup", finish);
  handle.addEventListener("pointercancel", finish);
}

function nudgeSpan(event, card, edge) {
  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
  if (!card.onSpan || !card.span) return;
  event.preventDefault();
  event.stopPropagation();
  const seconds = card.group.active.seconds || 0;
  const current = card.span[edge] * seconds;
  const step = event.shiftKey ? 0.01 : 0.1;
  card.onSpan(edge, current + (event.key === "ArrowRight" ? step : -step));
}

function input(type, name, value, extra) {
  const node = document.createElement("input");
  node.type = type;
  node.name = name;
  if (value != null) node.value = value;
  Object.assign(node, extra || {});
  return node;
}

function labeled(label, node) {
  const wrap = el("label", "field");
  wrap.append(el("span", "field-label", label), node);
  return wrap;
}

function segment(choices, current, onChange) {
  const group = el("div", "seg");
  group.setAttribute("role", "group");
  let value = String(current);
  const buttons = [];
  const paint = () => {
    for (const node of buttons) {
      const on = node.dataset.value === value;
      node.classList.toggle("is-on", on);
      node.setAttribute("aria-pressed", on ? "true" : "false");
    }
  };
  for (const [choice, label] of choices) {
    const node = el("button", null, label);
    node.type = "button";
    node.dataset.value = String(choice);
    node.addEventListener("click", () => {
      if (value === node.dataset.value || node.disabled) return;
      value = node.dataset.value;
      paint();
      if (onChange) onChange(value);
    });
    buttons.push(node);
    group.append(node);
  }
  paint();
  return {
    node: group,
    get value() { return value; },
    set(next) {
      value = String(next);
      paint();
    },
    disable(choice, off, why) {
      const node = buttons.find((item) => item.dataset.value === String(choice));
      if (!node) return;
      node.disabled = off;
      node.title = off ? why || "" : "";
    },
  };
}

function actionButton(glyph, label) {
  const node = el("button", "cut");
  withIcon(node, glyph, label);
  node.type = "button";
  return node;
}

function suffixed(labelText, node, unit) {
  const wrap = el("label", "field");
  wrap.append(el("span", "field-label", labelText));
  const box = el("span", "suffix-wrap");
  const unitEl = el("span", "suffix", unit);
  unitEl.setAttribute("aria-hidden", "true");
  box.append(node, unitEl);
  wrap.append(box);
  return wrap;
}

function fillSheet(panel, note, nodes, write, err) {
  panel.append(el("p", "sheet-note", note));
  for (const node of nodes) panel.append(node);
  const foot = el("div", "sheet-foot");
  foot.append(err, write);
  panel.append(foot);
}

function panelError() {
  return el("p", "form-error");
}

function editBody(clip, extra) {
  return { name: clip.name, audio_type: clipType(clip) || "music", ...extra };
}

function buildExtend(card) {
  const clip = card.group.active;
  const now = Number(clip.seconds) || 0;
  const next = Math.min(380, Math.round((now || 10) + 15));
  const length = input("number", "", next, { min: 0.5, max: 380, step: 0.5 });
  const measure = el("div", "sheet-measure");
  measure.append(suffixed("New length", length, "s"), el("span", "field-meta", `now ${fmtLength(now)}`));
  const prompt = document.createElement("textarea");
  prompt.rows = 2;
  prompt.placeholder = "Optional. What the new ending should do.";
  const write = actionButton("extend", "Extend");
  const err = panelError();
  fillSheet(card.panel, "Adds time after the end of this take.", [measure, labeled("Prompt", prompt)], write, err);
  write.addEventListener("click", () => runJob("/api/edit", editBody(clip, {
    mode: "continue",
    duration_seconds: Number(length.value),
    prompt: prompt.value,
  }), err, "Extending"));
}

function buildRestyle(card) {
  const clip = card.group.active;
  const prompt = document.createElement("textarea");
  prompt.rows = 3;
  prompt.placeholder = "What it should become.";
  const strength = segment(
    [["0.4", "Keep the shape"], ["0.6", "Shift the style"], ["0.85", "Loose"]],
    "0.6",
  );
  const how = el("div", "field");
  how.append(el("span", "field-label", "How far"), strength.node);
  const write = actionButton("restyle", "Restyle");
  const err = panelError();
  fillSheet(card.panel, "Keeps the timing of this take and changes its sound.", [labeled("Prompt", prompt), how], write, err);
  write.addEventListener("click", () => runJob("/api/edit", editBody(clip, {
    mode: "variation",
    prompt: prompt.value,
    strength: Number(strength.value),
  }), err, "Restyling"));
}

function trimSeconds(value) {
  return String(Math.round(Number(value) * 100) / 100);
}

function buildRepaint(card) {
  const clip = card.group.active;
  const length = Number(clip.seconds) || 10;
  const start = input("number", "", Math.round(length * 0.3 * 10) / 10, { min: 0, max: length, step: 0.01 });
  const end = input("number", "", Math.round(length * 0.7 * 10) / 10, { min: 0, max: length, step: 0.01 });
  const span = el("div", "sheet-span");
  span.append(suffixed("Start", start, "s"), suffixed("End", end, "s"), el("span", "field-meta", `of ${fmtLength(length)}`));
  const prompt = document.createElement("textarea");
  prompt.rows = 2;
  prompt.placeholder = "What should replace that span.";
  const write = actionButton("repaint", "Repaint");
  const err = panelError();
  const sync = () => setSpan(card, start.value, end.value, length);
  card.onSpan = (edge, seconds) => {
    const gap = Math.min(0.05, length * 0.05);
    let from = Number(start.value);
    let to = Number(end.value);
    if (!Number.isFinite(from)) from = 0;
    if (!Number.isFinite(to)) to = length;
    if (edge === "start") from = Math.min(Math.max(0, seconds), to - gap);
    else to = Math.max(Math.min(length, seconds), from + gap);
    start.value = trimSeconds(from);
    end.value = trimSeconds(to);
    sync();
  };
  start.addEventListener("input", sync);
  end.addEventListener("input", sync);
  fillSheet(card.panel, "Drag the edges on the wave, or type the span. The rest of the take stays.", [span, labeled("Prompt", prompt)], write, err);
  sync();
  write.addEventListener("click", () => runJob("/api/edit", editBody(clip, {
    mode: "inpaint",
    start_seconds: Number(start.value),
    end_seconds: Number(end.value),
    prompt: prompt.value,
  }), err, "Repainting"));
}

// ── export ───────────────────────────────────────────────────────────────────
const EXPORT_PRESETS = {
  sfx: { format: "ogg", rate: "48000", normalize: "peak", trim: true, mono: true, loop: false, fadeIn: 0, fadeOut: 0 },
  loop: { format: "ogg", rate: "48000", normalize: "loudness", lufs: -16, trim: false, mono: false, loop: true, cross: 200, fadeIn: 0, fadeOut: 0 },
  video: { format: "wav", rate: "48000", normalize: "loudness", lufs: -14, trim: false, mono: false, loop: false, fadeIn: 0, fadeOut: 0 },
};

function openExport(clip) {
  if (exportDialog && exportFor === clip.name) {
    exportDialog.close();
    return;
  }
  if (exportDialog) exportDialog.close();
  const dialog = document.createElement("dialog");
  dialog.className = "popup";
  const head = el("div", "popup-head");
  const titles = el("div", "popup-titles");
  const sub = el("p", "popup-sub", clip.seconds ? `${clipLabel(clip)} · ${fmtLength(clip.seconds)}` : clipLabel(clip));
  titles.append(el("h3", null, "Export"), sub);
  const close = button("popup-close", "x", "Close", { iconOnly: true });
  close.addEventListener("click", () => dialog.close());
  head.append(titles, close);
  const body = el("div", "popup-body");
  const foot = el("div", "popup-foot");
  buildFinish(body, foot, clip, () => dialog.close());
  dialog.append(head, body, foot);
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener("close", () => {
    stopSeam();
    dialog.remove();
    if (exportDialog === dialog) {
      exportDialog = null;
      exportFor = null;
    }
  });
  document.body.append(dialog);
  exportDialog = dialog;
  exportFor = clip.name;
  if (!reduceMotion()) dialog.classList.add("is-entering");
  dialog.showModal();
  if (!reduceMotion()) {
    const reveal = () => dialog.classList.remove("is-entering");
    requestAnimationFrame(() => requestAnimationFrame(reveal));
    window.setTimeout(reveal, 50);
  }
}

function labelCheck(box, text) {
  const label = el("label");
  label.append(box, el("span", null, text));
  return label;
}

function buildFinish(body, foot, clip, onDone) {
  const sfx = clipType(clip) === "sfx";
  const last = stored("audio-studio-export", null);
  const start = last || {
    preset: "custom", format: "wav", rate: "48000", normalize: sfx ? "peak" : "loudness", lufs: -16,
    trim: sfx, mono: false, loop: false, cross: 200, fadeIn: 0, fadeOut: 0,
  };
  let applying = false;
  const preset = segment([["custom", "Custom"], ["sfx", "Game effect"], ["loop", "Game loop"], ["video", "Video"]], start.preset || "custom", (value) => {
    if (value !== "custom") applyPreset(EXPORT_PRESETS[value]);
  });
  const format = segment([["wav", "WAV"], ["ogg", "OGG"], ["flac", "FLAC"], ["mp3", "MP3"]], start.format, changed);
  const rate = segment([["48000", "48 kHz"], ["44100", "44.1 kHz"]], start.rate, changed);
  const normalize = segment([["loudness", "Loudness"], ["peak", "Peak"], ["none", "Leave it"]], start.normalize, changed);
  const lufs = input("number", "target_lufs", start.lufs ?? -16, { min: -40, max: -5, step: 1, ariaLabel: "Target loudness" });
  const lufsField = suffixed("Target", lufs, "LUFS");
  lufsField.classList.add("lufs-field");
  const levelLine = el("div", "level-line");
  levelLine.append(normalize.node, lufsField);
  const fadeIn = input("number", "fade_in_ms", start.fadeIn ?? 0, { min: 0, max: 10000, step: 10 });
  const fadeOut = input("number", "fade_out_ms", start.fadeOut ?? 0, { min: 0, max: 10000, step: 10 });
  const fades = el("div", "fade-pair");
  fades.append(suffixed("Fade in", fadeIn, "ms"), suffixed("Fade out", fadeOut, "ms"));
  const loop = input("checkbox", "loop");
  loop.checked = Boolean(start.loop);
  const silence = input("checkbox", "trim_silence");
  silence.checked = Boolean(start.trim);
  const mono = input("checkbox", "mono");
  mono.checked = Boolean(start.mono);
  const cross = input("number", "loop_crossfade_ms", start.cross ?? 200, { min: 1, max: 5000, step: 10, ariaLabel: "Loop crossfade" });
  const checks = el("div", "option-rows");
  const loopRow = labelCheck(loop, "Seamless loop");
  const loopText = loopRow.lastChild;
  const crossRow = el("div", "cross-row");
  const crossBox = el("span", "suffix-wrap");
  crossBox.append(cross, el("span", "suffix", "ms"));
  const seamBtn = button("quiet seam", "ear", "Hear the seam", { title: "Play the end of the loop running into its start" });
  const crossLabel = el("label", "cross-label");
  crossLabel.append(el("span", null, "Crossfade"), crossBox);
  crossRow.append(crossLabel, seamBtn);
  checks.append(loopRow, crossRow, labelCheck(silence, "Trim silence at both ends"), labelCheck(mono, "Mono"));
  const note = el("p", "caption");
  const warn = el("p", "export-warn");
  const write = actionButton("save", "Export");
  const err = panelError();
  body.append(
    sheetBlock("Preset", preset.node),
    sheetBlock("Format", format.node),
    sheetBlock("Sample rate", rate.node),
    sheetBlock("Level", levelLine),
    fades,
    checks,
    warn,
  );
  foot.append(err, note, write);

  if (!studio.ffmpeg) {
    const why = "Needs ffmpeg";
    rate.disable("48000", true, why);
    normalize.disable("loudness", true, why);
    if (rate.value === "48000") rate.set("44100");
    if (normalize.value === "loudness") normalize.set(sfx ? "peak" : "none");
  }

  function applyPreset(values) {
    applying = true;
    format.set(values.format);
    rate.set(studio.ffmpeg ? values.rate : "44100");
    normalize.set(!studio.ffmpeg && values.normalize === "loudness" ? "peak" : values.normalize);
    if (values.lufs != null) lufs.value = values.lufs;
    loop.checked = values.loop;
    silence.checked = values.trim;
    mono.checked = values.mono;
    if (values.cross) cross.value = values.cross;
    fadeIn.value = values.fadeIn;
    fadeOut.value = values.fadeOut;
    applying = false;
    paint();
  }

  function changed() {
    if (!applying && preset.value !== "custom") preset.set("custom");
    paint();
  }

  function paint() {
    // MP3 pads the start and end of the file, so a loop would click at the seam.
    const padded = format.value === "mp3";
    if (padded) loop.checked = false;
    loop.disabled = padded;
    loopRow.classList.toggle("is-off", padded);
    loopText.textContent = padded ? "Seamless loop (use WAV, OGG or FLAC)" : "Seamless loop";
    lufsField.hidden = normalize.value !== "loudness";
    crossRow.hidden = !loop.checked;
    const parts = [format.value.toUpperCase(), rate.value === "44100" ? "44.1 kHz" : "48 kHz"];
    if (normalize.value === "loudness") {
      const level = Number(lufs.value);
      parts.push(Number.isFinite(level) && level < 0 ? `−${Math.abs(level)} LUFS` : `${lufs.value} LUFS`);
    } else if (normalize.value === "peak") parts.push("peak −1 dB");
    if (silence.checked) parts.push("trimmed");
    if (loop.checked) parts.push("loop");
    if (mono.checked) parts.push("mono");
    note.textContent = parts.join(" · ");
    warn.textContent = studio.ffmpeg ? "" : "48 kHz and Loudness need ffmpeg. On a Mac: brew install ffmpeg";
    warn.hidden = studio.ffmpeg;
  }

  for (const node of [lufs, fadeIn, fadeOut, cross]) node.addEventListener("input", changed);
  for (const node of [loop, silence, mono]) node.addEventListener("change", changed);
  seamBtn.addEventListener("click", () => previewSeam(clip, Number(cross.value), seamBtn, err));
  paint();

  const stem = clipLabel(clip).replace(/…$/, "").trim() || "take";
  write.addEventListener("click", async () => {
    const ext = format.value;
    const safe = stem.replace(/[\\/:*?"<>|]+/g, " ").replace(/\s+/g, " ").trim() || "take";
    const settings = {
      preset: preset.value, format: format.value, rate: rate.value, normalize: normalize.value,
      lufs: Number(lufs.value), trim: silence.checked, mono: mono.checked, loop: loop.checked,
      cross: Number(cross.value), fadeIn: Number(fadeIn.value), fadeOut: Number(fadeOut.value),
    };
    store("audio-studio-export", settings);
    const request = {
      name: clip.name,
      normalize: settings.normalize,
      target_lufs: settings.lufs,
      format: settings.format,
      sample_rate: Number(settings.rate),
      fade_in_ms: settings.fadeIn,
      fade_out_ms: settings.fadeOut,
      loop: settings.loop && settings.format !== "mp3",
      loop_crossfade_ms: settings.cross,
      trim_silence: settings.trim,
      mono: settings.mono,
      title: `${stem}_export`,
    };
    if (window.webkit?.messageHandlers?.pickSave) {
      const destination = await pickSavePath(`${safe}.${ext}`);
      if (!destination) return;
      request.destination = destination;
    }
    stopSeam();
    const result = await runJob("/api/process", request, err, "Exporting");
    if (!result) return;
    if (!request.destination) saveCopy({ name: result.path.split(/[/\\]/).pop() });
    if (onDone) onDone();
  });
}

function sheetBlock(label, node) {
  const wrap = el("div", "sheet-block");
  wrap.append(el("span", "field-label", label), node);
  return wrap;
}

let audioCtx = null;
let seamSource = null;
const decoded = new Map();

function stopSeam() {
  if (seamSource) {
    try { seamSource.stop(); } catch { /* already ended */ }
    seamSource = null;
  }
  $$(".seam.is-on").forEach((node) => node.classList.remove("is-on"));
}

async function previewSeam(clip, crossfadeMs, trigger, errNode) {
  if (seamSource) {
    stopSeam();
    return;
  }
  errNode.textContent = "";
  try {
    audioCtx = audioCtx || new AudioContext();
    let buffer = decoded.get(clip.name);
    if (!buffer) {
      const data = await fetch(`/media/${encodeURIComponent(clip.name)}`).then((r) => r.arrayBuffer());
      buffer = await audioCtx.decodeAudioData(data);
      decoded.set(clip.name, buffer);
    }
    const rate = buffer.sampleRate;
    const length = buffer.length;
    const n = Math.round(rate * crossfadeMs / 1000);
    if (n <= 0 || 2 * n >= length) throw new Error("The crossfade is too long for this take.");
    // The same fold as the export: the tail fades into the head.
    const loopLength = length - n;
    const span = Math.min(Math.round(rate * 2), Math.floor(loopLength / 2));
    const out = audioCtx.createBuffer(buffer.numberOfChannels, span * 2, rate);
    for (let channel = 0; channel < buffer.numberOfChannels; channel++) {
      const src = buffer.getChannelData(channel);
      const dst = out.getChannelData(channel);
      const at = (i) => {
        if (i < n) {
          const t = (i / Math.max(1, n - 1)) * (Math.PI / 2);
          return src[i] * Math.sin(t) + src[length - n + i] * Math.cos(t);
        }
        return src[i];
      };
      for (let k = 0; k < span; k++) {
        dst[k] = at(loopLength - span + k);
        dst[span + k] = at(k);
      }
    }
    player.pause();
    const source = audioCtx.createBufferSource();
    source.buffer = out;
    source.connect(audioCtx.destination);
    source.addEventListener("ended", () => {
      if (seamSource === source) stopSeam();
    });
    seamSource = source;
    trigger.classList.add("is-on");
    source.start();
  } catch (error) {
    stopSeam();
    errNode.textContent = error.message;
  }
}

const savePicks = new Map();
window.__resolveSavePick = (payload) => {
  const resolve = savePicks.get(payload.id);
  savePicks.delete(payload.id);
  if (resolve) resolve(payload.path || null);
};

function pickSavePath(name) {
  const bridge = window.webkit?.messageHandlers?.pickSave;
  if (!bridge) return Promise.resolve(null);
  const id = `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  return new Promise((resolve) => {
    savePicks.set(id, resolve);
    bridge.postMessage({ id, name });
  });
}

// ── jobs ─────────────────────────────────────────────────────────────────────
function friendly(message) {
  if (/ffmpeg not found/i.test(message)) return "ffmpeg is needed for 48 kHz and loudness. On a Mac: brew install ffmpeg";
  return message;
}

function setBusy(next) {
  busy = next;
  cutBtn.disabled = next || (isSong() && !studio.songs);
  $("#write-lyrics").disabled = next || !studio.songs;
  cutLabel.textContent = next ? "Working…" : "Generate";
  $$(".panel .cut, .popup .cut").forEach((node) => { node.disabled = next; });
  sleepBtn.disabled = next || sleepBtn.disabled;
  bulb.classList.toggle("is-cutting", next);
  if (next) bulb.classList.remove("is-warm");
}

function showJob(label) {
  $("#job-label").textContent = `${label}…`;
  $("#job-detail").textContent = "";
  $("#job-fill").style.width = "0%";
  jobEl.classList.add("is-indeterminate");
  $("#job-stop").hidden = true;
  jobEl.hidden = false;
}

function hideJob() {
  jobEl.hidden = true;
  currentJob = null;
}

function paintJob(job, label) {
  const total = job.total || 0;
  const done = job.done || 0;
  const detail = [];
  let fraction = null;
  if (job.loading) {
    detail.push(job.phase ? `${job.phase}. The first song after a break takes longer.` : "Loading the model. The first take after a break takes longer.");
  } else if (job.fraction != null) {
    fraction = job.fraction;
    if (job.phase) detail.push(job.phase.replace(/\.+$/, ""));
  } else if (total) {
    if (total > 1) detail.push(`Take ${Math.min(done + 1, total)} of ${total}`);
    fraction = done / total;
    if (job.expected) {
      const estimate = Math.min(0.97, job.working / job.expected);
      fraction = Math.max(fraction, estimate);
      const left = Math.max(0, Math.round(job.expected - job.working));
      detail.push(left > 1 ? `about ${left}s left` : "almost done");
    }
  }
  detail.push(`${Math.round(job.elapsed || 0)}s`);
  if (job.stopping) detail.unshift("Stopping after this take");
  $("#job-label").textContent = `${label}…`;
  $("#job-detail").textContent = detail.join(" · ");
  jobEl.classList.toggle("is-indeterminate", fraction == null);
  if (fraction != null) $("#job-fill").style.width = `${Math.round(fraction * 100)}%`;
  const stop = $("#job-stop");
  stop.hidden = !(total > 1 && total - done > 1) || job.stopping;
}

async function watchJob(id, label) {
  currentJob = { id, label };
  showJob(label);
  for (;;) {
    const job = await api(`/api/jobs/${id}`);
    paintJob(job, label);
    if (job.status === "done") return job;
    if (job.status === "error") throw new Error(job.error || "The job failed.");
    await sleep(450);
  }
}

function notify(title, body) {
  if (document.hasFocus() && !document.hidden) return;
  const bridge = window.webkit?.messageHandlers?.notify;
  if (bridge) bridge.postMessage({ title, body });
  else if ("Notification" in window && Notification.permission === "granted") {
    try { new Notification(title, { body }); } catch { /* not allowed here */ }
  }
  document.title = `● ${title} · Audio Studio`;
}

async function runJob(path, body, errorNode, label = "Generating") {
  const target = errorNode || errorEl;
  target.textContent = "";
  if (busy) return null;
  setBusy(true);
  try {
    const queued = await post(path, body);
    sessionStorage.setItem(JOB_KEY, JSON.stringify({ id: queued.id, label }));
    const job = await watchJob(queued.id, label);
    const result = job.result || {};
    const names = new Set();
    for (const candidate of result.candidates || []) names.add(candidate.path.split(/[/\\]/).pop());
    if (result.path && !body.destination) names.add(result.path.split(/[/\\]/).pop());
    await loadLibrary(names);
    let message;
    if (body.destination) {
      const folder = String(body.destination).split(/[/\\]/).slice(0, -1).pop();
      message = folder ? `Saved to ${folder}` : "Saved";
    } else if (job.total > 1 && job.done < job.total) {
      message = `Kept ${job.done} of ${job.total} takes`;
    } else {
      message = result.wall_seconds ? `Ready in ${result.wall_seconds}s` : "Done";
    }
    showToast(message);
    setStatus(message);
    notify(DONE_TITLE[label] || "Done", clipLabelFromResult(result) || message);
    return result;
  } catch (error) {
    target.textContent = friendly(error.message);
    setStatus(`${label} failed`);
    notify(`${label} failed`, error.message);
    return null;
  } finally {
    sessionStorage.removeItem(JOB_KEY);
    hideJob();
    setBusy(false);
    refreshStatus();
  }
}

function clipLabelFromResult(result) {
  const first = (result.candidates || [])[0];
  const name = first ? first.path.split(/[/\\]/).pop() : null;
  const clip = name ? clips.find((item) => item.name === name) : null;
  return clip ? clipLabel(clip) : "";
}

$("#job-stop").addEventListener("click", async () => {
  if (!currentJob) return;
  try {
    const job = await post(`/api/jobs/${currentJob.id}/stop`, {});
    paintJob(job, currentJob.label);
  } catch (error) {
    showToast(error.message);
  }
});

// ── composer ─────────────────────────────────────────────────────────────────
function closeCombos(except) {
  $$(".combo.is-open").forEach((combo) => {
    if (combo !== except) combo.classList.remove("is-open");
  });
}

function comboField(combo) {
  return combo.querySelector("textarea, input");
}

function fitField(field) {
  if (!field || field.tagName !== "TEXTAREA") return;
  const flat = field.value.replace(/\s*\n\s*/g, " ");
  if (flat !== field.value) field.value = flat;
  field.style.height = "auto";
  field.style.height = `${Math.min(field.scrollHeight, 86)}px`;
}

function filterCombo(combo) {
  const field = comboField(combo);
  const text = field.value.trim().toLowerCase();
  combo.querySelectorAll(".combo-menu button").forEach((node) => {
    const hay = `${node.dataset.label} ${node.dataset.value}`.toLowerCase();
    node.hidden = text.length > 0 && !hay.includes(text) && node.dataset.value !== field.value;
    node.classList.toggle("is-on", node.dataset.value === field.value);
  });
}

function placeCombo(combo) {
  const menu = combo.querySelector(".combo-menu");
  const composer = combo.closest(".composer");
  if (!menu || !composer) return;
  menu.style.top = "auto";
  menu.style.bottom = "calc(100% + 4px)";
  let menuBox = menu.getBoundingClientRect();
  const limit = () => composer.getBoundingClientRect();
  if (menuBox.top >= limit().top + 4) return;
  menu.style.bottom = "auto";
  menu.style.top = "calc(100% + 4px)";
  menuBox = menu.getBoundingClientRect();
  const overflow = menuBox.bottom - limit().bottom + 8;
  if (overflow > 0) composer.scrollTop += overflow;
}

function openCombo(combo) {
  closeCombos(combo);
  combo.classList.add("is-open");
  filterCombo(combo);
  placeCombo(combo);
}

function buildCombos() {
  $$("[data-combo]").forEach((combo) => {
    const field = comboField(combo);
    const menu = combo.querySelector(".combo-menu");
    const toggle = combo.querySelector(".combo-toggle");
    for (const [glyph, label, value] of SFX_CHIPS[combo.dataset.combo]) {
      const node = el("button");
      node.type = "button";
      node.dataset.value = value;
      node.dataset.label = label;
      node.title = value;
      withIcon(node, glyph, label);
      node.addEventListener("mousedown", (event) => event.preventDefault());
      node.addEventListener("click", () => {
        field.value = value;
        fitField(field);
        combo.classList.remove("is-open");
        schedulePreview();
      });
      menu.append(node);
    }
    toggle.addEventListener("mousedown", (event) => event.preventDefault());
    toggle.addEventListener("click", () => {
      if (combo.classList.contains("is-open")) combo.classList.remove("is-open");
      else field.focus();
    });
    field.addEventListener("pointerdown", () => openCombo(combo));
    field.addEventListener("focus", () => openCombo(combo));
    field.addEventListener("input", () => {
      fitField(field);
      openCombo(combo);
    });
    field.addEventListener("keydown", (event) => {
      const items = [...menu.querySelectorAll("button:not([hidden])")];
      const current = menu.querySelector("button.is-active");
      const index = items.indexOf(current);
      if (event.key === "ArrowDown") {
        event.preventDefault();
        openCombo(combo);
        const next = items[index + 1] || items[0];
        items.forEach((item) => item.classList.remove("is-active"));
        if (next) next.classList.add("is-active");
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        const next = items[index - 1] || items.at(-1);
        items.forEach((item) => item.classList.remove("is-active"));
        if (next) next.classList.add("is-active");
      } else if (event.key === "Enter") {
        event.preventDefault();
        if (combo.classList.contains("is-open") && current) field.value = current.dataset.value;
        fitField(field);
        combo.classList.remove("is-open");
        schedulePreview();
      } else if (event.key === "Escape") {
        combo.classList.remove("is-open");
      } else if (event.key === "Tab") {
        combo.classList.remove("is-open");
      }
    });
  });
  document.addEventListener("pointerdown", (event) => {
    if (!event.target.closest(".combo")) closeCombos();
  });
}

function formData() {
  return Object.fromEntries(new FormData(form));
}

function generateBody() {
  const data = formData();
  return {
    audio_type: data.audio_type,
    title: data.title,
    prompt: data.prompt,
    sound_source: data.sound_source,
    sound_action: data.sound_action,
    sound_material: data.sound_material,
    sound_space: data.sound_space,
    duration_seconds: data.duration_seconds,
    bpm: data.bpm,
    variations: data.variations,
    seed: data.seed,
    cfg: data.cfg,
    steps: data.steps,
    negative_prompt: data.negative_prompt,
  };
}

function syncType() {
  const type = form.audio_type.value;
  // Safari does not restyle :has(input:checked) when a script sets the radio,
  // so the selected pill also carries a class.
  for (const label of $$(".types label")) label.classList.toggle("is-on", label.querySelector("input").checked);
  reveal($(".sfx-fields", form), type === "sfx");
  reveal($("#song-fields"), type === "song");
  $("#bpm-field").hidden = type === "sfx" || type === "raw";
  $("#reads-toggle").hidden = type === "song";
  // Guidance, steps and Avoid are Stable Audio settings; a song keeps its title.
  for (const node of [$(".measures", form), $(".settings-note", form), form.negative_prompt.closest(".field")]) {
    node.hidden = type === "song";
  }
  form.prompt.placeholder = PLACEHOLDERS[type];
  $("#prompt-hint").textContent = HINTS[type];
  if (!durationTouched) form.duration_seconds.value = DEFAULT_LENGTH[type];
  // Coming from a short effect or loop, a song would end before it starts singing.
  if (type === "song" && !(Number(form.duration_seconds.value) >= SONG_MIN_LENGTH)) {
    form.duration_seconds.value = DEFAULT_LENGTH.song;
  }
  paintChips();
  schedulePreview();
  paintDraft();
  paintSongInstall();
  paintSongNote();
}

function isSong() {
  return form.audio_type.value === "song";
}

// A song shorter than this rarely gets to the vocals: intros take the first seconds.
const SONG_MIN_LENGTH = 30;

function paintSongNote() {
  reveal($("#song-note"), isSong() && form.instrumental.checked && Boolean(form.lyrics.value.trim()));
}

form.lyrics.addEventListener("input", () => {
  if (form.lyrics.value.trim() && form.instrumental.checked) {
    form.instrumental.checked = false;
    showToast("Instrumental is off now that the song has lyrics");
  }
  paintSongNote();
});
form.instrumental.addEventListener("change", paintSongNote);

async function writeLyrics() {
  errorEl.textContent = "";
  const idea = form.prompt.value.trim();
  if (!idea) {
    errorEl.textContent = "Describe the song first; the lyrics are written from that.";
    form.prompt.focus();
    return;
  }
  if (busy) return;
  const before = {
    prompt: form.prompt.value, lyrics: form.lyrics.value, instrumental: form.instrumental.checked,
    language: form.vocal_language.value, duration: form.duration_seconds.value, bpm: form.bpm.value,
  };
  setBusy(true);
  try {
    const queued = await post("/api/song/lyrics", { idea, vocal_language: form.vocal_language.value });
    const job = await watchJob(queued.id, "Writing lyrics");
    const written = job.result || {};
    if (!written.lyrics) throw new Error("ACE-Step returned no lyrics. Try a fuller description.");
    form.lyrics.value = written.lyrics;
    form.instrumental.checked = false;
    // A bare idea ("Xmas") becomes the fuller style ACE-Step wrote; a real description stays.
    if (written.caption && idea.split(/\s+/).length <= 4) form.prompt.value = written.caption;
    if (form.vocal_language.value === "unknown" && written.language
        && [...form.vocal_language.options].some((option) => option.value === written.language)) {
      form.vocal_language.value = written.language;
    }
    if (written.duration) {
      form.duration_seconds.value = Math.round(Math.min(240, Math.max(SONG_MIN_LENGTH, Number(written.duration))));
    }
    if (!form.bpm.value && written.bpm) form.bpm.value = written.bpm;
    paintChips();
    schedulePreview();
    paintSongNote();
    showToast("Lyrics written. Edit them or generate.", {
      label: "Undo",
      run: () => {
        form.prompt.value = before.prompt;
        form.lyrics.value = before.lyrics;
        form.instrumental.checked = before.instrumental;
        form.vocal_language.value = before.language;
        form.duration_seconds.value = before.duration;
        form.bpm.value = before.bpm;
        paintChips();
        schedulePreview();
        paintSongNote();
      },
    });
  } catch (error) {
    errorEl.textContent = friendly(error.message);
  } finally {
    hideJob();
    setBusy(false);
    refreshStatus();
  }
}

$("#write-lyrics").addEventListener("click", writeLyrics);

function paintSongInstall() {
  const missing = isSong() && !studio.songs;
  reveal($("#song-install"), missing);
  $("#write-lyrics").disabled = busy || !studio.songs;
  cutBtn.disabled = busy || missing;
  cutBtn.title = missing ? "Download ACE-Step 1.5 first" : "Generate (⌘↩)";
}

function promptWords() {
  const data = formData();
  const parts = [data.prompt];
  if (data.audio_type === "sfx") parts.push(...SOUND_FIELDS.map((key) => data[key]));
  if (data.audio_type === "song") parts.push(data.lyrics);
  return parts.join(" ").split(/\s+/).filter(Boolean).length;
}

function paintPromptHelp() {
  if (isSong()) {
    const chars = form.prompt.value.length;
    const count = $("#word-count");
    count.textContent = chars ? `${chars} / ${SONG_CHARS}` : "";
    count.classList.toggle("is-over", chars > SONG_CHARS);
    const warn = $("#prompt-warn");
    if (chars > SONG_CHARS) warn.textContent = `The style description stops at ${SONG_CHARS} characters.`;
    reveal(warn, chars > SONG_CHARS);
    return;
  }
  const words = promptWords();
  const count = $("#word-count");
  count.textContent = words ? `${words} / ${WORD_LIMIT} words` : "";
  count.classList.toggle("is-over", words > WORD_LIMIT);
  const text = [form.prompt.value, ...SOUND_FIELDS.map((key) => form.elements[key].value)].join(" ");
  const notes = [];
  if (form.audio_type.value !== "raw" && VOCAL_WORDS.test(text)) {
    notes.push("Stable Audio cannot sing. Words about vocals usually make the result worse.");
  }
  if (NON_ENGLISH.test(text)) notes.push("Prompts work best in English.");
  if (words > WORD_LIMIT) notes.push("Long prompts are followed less closely. Try one or two dense sentences.");
  const warn = $("#prompt-warn");
  if (notes.length) warn.textContent = notes.join(" ");
  reveal(warn, Boolean(notes.length));
}

let previewTimer = 0;
let previewSeq = 0;

function paintStarterChips() {
  // An empty reel already shows the big idea board.
  // The ideas are Stable Audio prompts, so the Song tab leaves them out.
  const empty = !promptWords() && !remixFrom && clips.length > 0 && !isSong();
  reveal($("#starter-chips"), empty);
}

function buildStarterChips() {
  const row = $("#chips-row");
  for (const item of STARTERS) {
    const node = button("starter", item.icon, item.title, { title: item.prompt });
    node.addEventListener("click", () => applyStarter(item));
    row.append(node);
  }
}

function schedulePreview() {
  paintPromptHelp();
  paintStarterChips();
  clearTimeout(previewTimer);
  previewTimer = setTimeout(updatePreview, 260);
}

let previewOpen = Boolean(stored("audio-studio-preview", false));

async function updatePreview() {
  const seq = ++previewSeq;
  const box = $("#model-reads");
  const toggle = $("#reads-toggle");
  const words = isSong() ? 0 : promptWords();
  toggle.disabled = !words;
  toggle.setAttribute("aria-expanded", String(previewOpen && Boolean(words)));
  toggle.classList.toggle("is-on", previewOpen && Boolean(words));
  if (!words || !previewOpen) {
    reveal(box, false);
    return;
  }
  try {
    const result = await post("/api/prompt", generateBody());
    if (seq !== previewSeq) return;
    $("#model-text").textContent = result.prompt_used;
    $("#model-len").textContent = `· ${fmtLength(result.seconds)}`;
    reveal(box, true);
  } catch {
    if (seq === previewSeq) reveal(box, false);
  }
}

$("#reads-toggle").addEventListener("click", () => {
  previewOpen = !previewOpen;
  store("audio-studio-preview", previewOpen);
  clearTimeout(previewTimer);
  updatePreview();
});

function setType(type) {
  const radio = form.querySelector(`input[name="audio_type"][value="${type}"]`);
  if (radio) radio.checked = true;
  syncType();
}

function clearSoundFields() {
  for (const name of SOUND_FIELDS) {
    const field = form.elements[name];
    field.value = "";
    fitField(field);
  }
}

function applyStarter(item) {
  clearRemix();
  durationTouched = true;
  setType(item.type);
  form.prompt.value = item.prompt;
  form.duration_seconds.value = item.seconds;
  form.bpm.value = item.bpm || "";
  clearSoundFields();
  paintChips();
  schedulePreview();
  form.prompt.focus();
}

function applyRemix(clip) {
  if (!clip.remix) return;
  setDraft(isDraft(clip));
  applyRecipe(clip.remix, { label: clipLabel(clip), prefix: "Remix of" });
}

function applyRecipe(recipe, { label, prefix }) {
  durationTouched = true;
  setType(recipe.audio_type || "music");
  form.prompt.value = recipe.prompt || "";
  form.lyrics.value = recipe.lyrics || "";
  form.instrumental.checked = Boolean(recipe.instrumental) && !recipe.lyrics && recipe.audio_type === "song";
  form.vocal_language.value = recipe.vocal_language || "unknown";
  const fields = recipe.sound_fields || {};
  form.sound_source.value = fields.source || "";
  form.sound_action.value = fields.action || "";
  form.sound_material.value = fields.material || "";
  form.sound_space.value = fields.space || "";
  SOUND_FIELDS.forEach((name) => fitField(form.elements[name]));
  if (!form.prompt.value && recipe.audio_type === "sfx" && !Object.values(fields).some(Boolean)) {
    form.prompt.value = recipe.original_idea || "";
  }
  if (recipe.audio_type === "sfx" && Object.values(fields).some(Boolean)) setDetails(true);
  form.duration_seconds.value = recipe.seconds || "";
  form.bpm.value = recipe.bpm || "";
  form.cfg.value = recipe.cfg ?? 1;
  form.steps.value = recipe.steps ?? 8;
  form.negative_prompt.value = recipe.negative_prompt || "";
  form.elements.title.value = "";
  form.seed.value = "";
  remixFrom = { seed: recipe.seed, label };
  $("#remix-prefix").textContent = prefix;
  $("#remix-name").textContent = label;
  const keep = $("#remix-seed");
  keep.checked = false;
  keep.disabled = !Number.isFinite(recipe.seed);
  keep.parentElement.title = Number.isFinite(recipe.seed) ? `Seed ${recipe.seed}` : "";
  reveal($("#remix-note"), true);
  paintStarterChips();
  paintChips();
  schedulePreview();
  form.prompt.focus();
  if (window.matchMedia("(max-width: 860px)").matches) {
    $(".dock").scrollIntoView({ block: "end", behavior: reduceMotion() ? "auto" : "smooth" });
  }
}

function clearRemix() {
  remixFrom = null;
  reveal($("#remix-note"), false);
  if ($("#remix-seed").checked) form.seed.value = "";
  $("#remix-seed").checked = false;
  paintStarterChips();
  paintChips();
}

$("#remix-seed").addEventListener("change", (event) => {
  form.seed.value = event.target.checked && remixFrom ? remixFrom.seed : "";
  paintChips();
});
$("#remix-clear").addEventListener("click", clearRemix);

// ── detail settings ──────────────────────────────────────────────────────────
const details = $("#more");
const detailsBody = $("#more-body");

function setDetails(open) {
  if (details.open === open && !detailsBody._reveal) return;
  details.dataset.want = open ? "open" : "closed";
  if (open) {
    details.open = true;
    detailsBody.hidden = true;
    reveal(detailsBody, true, { duration: 260 });
  } else {
    reveal(detailsBody, false, { duration: 200 });
    const finish = () => {
      if (!detailsBody._reveal) {
        details.open = false;
        detailsBody.hidden = false;
      }
    };
    if (detailsBody._reveal) detailsBody._reveal.addEventListener("finish", finish, { once: true });
    else finish();
  }
}

$("summary", details).addEventListener("click", (event) => {
  event.preventDefault();
  const wanted = details.dataset.want ? details.dataset.want === "open" : details.open;
  setDetails(!wanted);
});

// ── chips ────────────────────────────────────────────────────────────────────
function chipText(chip) {
  const field = chip.querySelector(".chip-input");
  const raw = field.value.trim();
  const format = chip.dataset.format;
  if (format === "takes") {
    const n = Number(raw) || 1;
    return n === 1 ? "1 take" : `${n} takes`;
  }
  if (!raw) return chip.dataset.empty || "";
  if (format === "seconds") {
    const value = Number(raw);
    if (!Number.isFinite(value)) return chip.dataset.empty || "";
    return fmtLength(value);
  }
  if (format === "seed") return `Seed ${raw}`;
  if (chip.id === "bpm-field") return `${raw} BPM`;
  return raw;
}

function paintChips() {
  $$(".chip").forEach((chip) => {
    const value = chip.querySelector(".chip-value");
    const field = chip.querySelector(".chip-input");
    if (value) value.textContent = chipText(chip);
    chip.classList.toggle("is-set", field.value.trim() !== "" && chip.dataset.format !== "takes" && chip.dataset.format !== "seconds");
    chip.querySelectorAll(".chip-menu button").forEach((node) => {
      node.classList.toggle("is-on", node.dataset.value === field.value);
    });
  });
}

function closeChip(chip) {
  chip.classList.remove("is-open");
  const face = chip.querySelector(".chip-face");
  if (face) face.setAttribute("aria-expanded", "false");
  paintChips();
}

function openChip(chip) {
  $$(".chip.is-open").forEach((open) => {
    if (open !== chip) closeChip(open);
  });
  chip.classList.add("is-open");
  const face = chip.querySelector(".chip-face");
  if (face) face.setAttribute("aria-expanded", "true");
  const field = chip.querySelector(".chip-input");
  field.focus();
  field.select();
}

function buildChips() {
  $$(".chip").forEach((chip) => {
    const field = chip.querySelector(".chip-input");
    const face = chip.querySelector(".chip-face");
    const menu = chip.querySelector(".chip-menu");
    const presets = (chip.dataset.presets || "").split(",").filter(Boolean);
    if (chip.dataset.format === "seed") presets.unshift("");
    for (const preset of presets) {
      const node = el("button");
      node.type = "button";
      node.dataset.value = preset;
      if (chip.dataset.format === "seed") node.textContent = "Any seed";
      else if (chip.dataset.format === "seconds") node.textContent = fmtLength(Number(preset));
      else if (chip.dataset.format === "takes") node.textContent = preset === "1" ? "1 take" : `${preset} takes`;
      else node.textContent = preset;
      // mousedown keeps focus in the field; click applies, so keyboard users can pick too.
      node.addEventListener("mousedown", (event) => event.preventDefault());
      node.addEventListener("click", () => {
        field.value = preset;
        field.dispatchEvent(new Event("input", { bubbles: true }));
        closeChip(chip);
        face.focus();
      });
      menu.append(node);
    }
    menu.hidden = !presets.length;
    const show = () => openChip(chip);
    face.addEventListener("click", show);
    chip.querySelector(".ico").addEventListener("click", show);
    field.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== "Escape") return;
      event.preventDefault();
      closeChip(chip);
      face.focus();
    });
    menu.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      closeChip(chip);
      face.focus();
    });
    field.addEventListener("input", paintChips);
  });
  document.addEventListener("pointerdown", (event) => {
    $$(".chip.is-open").forEach((chip) => {
      if (!chip.contains(event.target)) closeChip(chip);
    });
  });
  document.addEventListener("focusin", (event) => {
    $$(".chip.is-open").forEach((chip) => {
      if (!chip.contains(event.target)) closeChip(chip);
    });
  });
}

// ── settings and theme ───────────────────────────────────────────────────────
const settingsPop = $("#settings-pop");
const settingsToggle = $("#settings-toggle");

function placeSettings() {
  const box = settingsToggle.getBoundingClientRect();
  const width = Math.min(settingsPop.offsetWidth || 320, window.innerWidth - 16);
  settingsPop.style.left = `${Math.max(8, Math.min(window.innerWidth - width - 8, box.right - width))}px`;
  settingsPop.style.top = `${box.bottom + 8}px`;
  settingsPop.style.maxHeight = `${Math.max(200, window.innerHeight - box.bottom - 16)}px`;
}

function openSettings() {
  closeMenu();
  settingsPop.hidden = false;
  placeSettings();
  settingsToggle.setAttribute("aria-expanded", "true");
  refreshStatus();
  const first = $("button:not(:disabled)", settingsPop);
  if (first) first.focus({ preventScroll: true });
}

function closeSettings({ focus = false } = {}) {
  if (settingsPop.hidden) return;
  settingsPop.hidden = true;
  settingsToggle.setAttribute("aria-expanded", "false");
  if (focus) settingsToggle.focus();
}

settingsToggle.addEventListener("click", () => {
  if (settingsPop.hidden) openSettings();
  else closeSettings();
});
settingsPop.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    event.preventDefault();
    closeSettings({ focus: true });
  }
});
window.addEventListener("resize", () => {
  if (!settingsPop.hidden) placeSettings();
});

function applyTheme(choice, { save = true } = {}) {
  const value = choice === "light" || choice === "dark" ? choice : "system";
  if (value === "system") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = value;
  for (const node of $$("#theme-seg button")) {
    const on = node.dataset.themeChoice === value;
    node.classList.toggle("is-on", on);
    node.setAttribute("aria-pressed", String(on));
  }
  if (save) store("audio-studio-theme", value === "system" ? null : value);
  // The Mac app matches its window chrome (title bar, traffic lights) to the page.
  window.webkit?.messageHandlers?.theme?.postMessage(value);
  requestAnimationFrame(redrawAll);
}

$("#theme-seg").addEventListener("click", (event) => {
  const node = event.target.closest("button");
  if (node) applyTheme(node.dataset.themeChoice);
});

// ── library ──────────────────────────────────────────────────────────────────
let library = [];
let libraryLoaded = false;
let libraryTab = stored("audio-studio-library-tab", "saved");
let libraryTag = null;

async function loadLibraryPrompts() {
  const data = await api("/api/prompts");
  library = data.prompts || [];
  libraryLoaded = true;
  $("#lib-count").title = data.path || "";
}

function recipeEntry(recipe, title) {
  return {
    title: recipe.title || title || "",
    audio_type: recipe.audio_type || "music",
    prompt: recipe.prompt || (!Object.values(recipe.sound_fields || {}).some(Boolean) ? recipe.original_idea || "" : ""),
    sound_fields: recipe.sound_fields || {},
    seconds: recipe.seconds,
    bpm: recipe.bpm,
    seed: recipe.seed,
    cfg: recipe.cfg,
    steps: recipe.steps,
    negative_prompt: recipe.negative_prompt,
    lyrics: recipe.lyrics || "",
    instrumental: Boolean(recipe.instrumental),
    vocal_language: recipe.vocal_language,
    tags: [],
  };
}

function composerEntry() {
  const data = formData();
  return {
    title: data.title || "",
    audio_type: data.audio_type,
    prompt: data.prompt,
    sound_fields: data.audio_type === "sfx" ? {
      source: data.sound_source, action: data.sound_action, material: data.sound_material, space: data.sound_space,
    } : {},
    seconds: data.duration_seconds,
    bpm: data.bpm,
    seed: data.seed,
    cfg: data.cfg,
    steps: data.steps,
    negative_prompt: data.negative_prompt,
    lyrics: data.audio_type === "song" ? data.lyrics : "",
    instrumental: data.audio_type === "song" && Boolean(data.instrumental),
    vocal_language: data.audio_type === "song" ? data.vocal_language : null,
    tags: [],
  };
}

function entryText(entry) {
  const text = entry.prompt || Object.values(entry.sound_fields || {}).filter(Boolean).join(", ");
  if (entry.lyrics) return `${text}${text ? " · " : ""}“${entry.lyrics.split("\n").find((line) => line && !line.startsWith("[")) || ""}…”`;
  return text;
}

function setLibraryTab(tab) {
  libraryTab = tab;
  store("audio-studio-library-tab", tab);
  for (const node of $$("#lib-tabs button")) {
    const on = node.dataset.tab === tab;
    node.classList.toggle("is-on", on);
    node.setAttribute("aria-pressed", String(on));
  }
  renderLibrary();
}

function renderLibrary() {
  const body = $("#lib-body");
  const tagsEl = $("#lib-tags");
  const saved = libraryTab === "saved";
  $(".lib-search").hidden = !saved;
  $("#lib-foot").hidden = !saved;
  tagsEl.hidden = true;
  body.replaceChildren();
  if (!saved) {
    renderIdeas(body, { compact: true });
    return;
  }
  if (!libraryLoaded) {
    body.append(el("p", "lib-empty", "Loading…"));
    return;
  }
  const allTags = [...new Set(library.flatMap((entry) => entry.tags || []))].sort();
  if (allTags.length) {
    tagsEl.hidden = false;
    tagsEl.replaceChildren(...allTags.map((tag) => {
      const node = el("button", `lib-tag${tag === libraryTag ? " is-on" : ""}`, tag);
      node.type = "button";
      node.setAttribute("aria-pressed", String(tag === libraryTag));
      node.addEventListener("click", () => {
        libraryTag = libraryTag === tag ? null : tag;
        renderLibrary();
      });
      return node;
    }));
  }
  const words = $("#lib-search").value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const shown = library.filter((entry) => {
    if (libraryTag && !(entry.tags || []).includes(libraryTag)) return false;
    const hay = [entry.title, entryText(entry), ...(entry.tags || []), TYPE_LABEL[entry.audio_type]].join(" ").toLowerCase();
    return words.every((word) => hay.includes(word));
  });
  $("#lib-count").textContent = library.length ? `${library.length} saved` : "";
  if (!library.length) {
    const empty = el("div", "lib-empty");
    empty.append(
      el("p", "lib-empty-title", "No saved prompts yet"),
      el("p", null, "Save the prompt you are writing with Save under it, or a take's prompt from its ⋯ menu."),
    );
    body.append(empty);
    return;
  }
  if (!shown.length) {
    body.append(el("p", "lib-empty", "Nothing matches."));
    return;
  }
  for (const entry of shown) body.append(libraryRow(entry));
}

function libraryRow(entry) {
  const row = el("div", "lib-row");
  const main = el("button", "lib-main");
  main.type = "button";
  const top = el("span", "lib-top");
  top.append(el("span", "lib-title", entry.title || "Untitled"), el("span", "take-kind", TYPE_LABEL[entry.audio_type] || entry.audio_type));
  if (Number.isFinite(entry.seed)) top.append(el("span", "lib-seed", `seed ${entry.seed}`));
  main.append(top, el("span", "lib-text", entryText(entry)));
  if ((entry.tags || []).length) main.append(el("span", "lib-row-tags", entry.tags.map((tag) => `#${tag}`).join("  ")));
  main.title = entryText(entry);
  main.addEventListener("click", () => useLibraryEntry(entry));
  const tools = el("div", "lib-tools");
  const edit = button("icon-btn", "rename", "Edit", { iconOnly: true });
  edit.addEventListener("click", () => openSaveDialog(entry, { seedOn: Number.isFinite(entry.seed) }));
  const remove = button("icon-btn", "trash", "Delete", { iconOnly: true });
  remove.addEventListener("click", () => deleteLibraryEntry(entry));
  tools.append(edit, remove);
  row.append(main, tools);
  return row;
}

function useLibraryEntry(entry) {
  closeIdeas();
  applyRecipe({
    ...entry,
    sound_fields: entry.sound_fields || {},
    title: entry.title,
  }, { label: entry.title || "a saved prompt", prefix: "From library:" });
  if (Number.isFinite(entry.seed)) {
    $("#remix-seed").checked = true;
    form.seed.value = entry.seed;
    paintChips();
  }
  post(`/api/prompts/${encodeURIComponent(entry.id)}/used`, {}).catch(() => { /* counting is optional */ });
}

async function deleteLibraryEntry(entry) {
  try {
    await post(`/api/prompts/${encodeURIComponent(entry.id)}/delete`, {});
    library = library.filter((item) => item.id !== entry.id);
    renderLibrary();
    showToast(`Deleted “${entry.title}”`, {
      label: "Undo",
      run: async () => {
        await post("/api/prompts", entry);
        await loadLibraryPrompts();
        renderLibrary();
      },
    });
  } catch (error) {
    showToast(error.message);
  }
}

async function openIdeas() {
  const pop = $("#ideas-pop");
  pop.hidden = false;
  $("#ideas-toggle").setAttribute("aria-expanded", "true");
  setLibraryTab(libraryTab);
  if (!libraryLoaded) {
    try {
      await loadLibraryPrompts();
    } catch (error) {
      showToast(error.message);
    }
    if (libraryTab === "saved" && !library.length && !$("#lib-search").value) setLibraryTab("ideas");
    else renderLibrary();
  }
  const first = $(".lib-main, .idea", pop);
  if (first) first.focus({ preventScroll: true });
}

function closeIdeas() {
  $("#ideas-pop").hidden = true;
  $("#ideas-toggle").setAttribute("aria-expanded", "false");
}

$("#lib-tabs").addEventListener("click", (event) => {
  const node = event.target.closest("button");
  if (node) setLibraryTab(node.dataset.tab);
});
$("#lib-search").addEventListener("input", renderLibrary);
$("#lib-export").addEventListener("click", () => {
  const link = document.createElement("a");
  link.href = "/api/prompts/export";
  link.download = "audio-studio-prompts.json";
  document.body.append(link);
  link.click();
  link.remove();
});
$("#lib-import").addEventListener("click", () => $("#lib-file").click());
$("#lib-file").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  try {
    const result = await api("/api/prompts/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: await file.text(),
    });
    await loadLibraryPrompts();
    setLibraryTab("saved");
    showToast(result.added ? `Added ${result.added} ${result.added === 1 ? "prompt" : "prompts"}` : "Nothing new in that file");
  } catch (error) {
    showToast(error.message);
  }
});

function openSaveDialog(entry, { seedOn = false } = {}) {
  closeIdeas();
  closeMenu();
  const dialog = document.createElement("dialog");
  dialog.className = "popup save-popup";
  const head = el("div", "popup-head");
  const titles = el("div", "popup-titles");
  titles.append(el("h3", null, entry.id ? "Edit saved prompt" : "Save prompt"),
    el("p", "popup-sub", `${TYPE_LABEL[entry.audio_type] || ""}${entry.seconds ? ` · ${fmtLength(Number(entry.seconds))}` : ""}`));
  const close = button("popup-close", "x", "Close", { iconOnly: true });
  close.addEventListener("click", () => dialog.close());
  head.append(titles, close);
  const body = el("div", "popup-body");
  const name = input("text", "title", entry.title || "", { maxLength: 80, placeholder: "Named from the prompt" });
  const tags = input("text", "tags", (entry.tags || []).join(", "), { placeholder: "door, foley, ui" });
  const preview = el("p", "save-preview", entryText(entry));
  body.append(labeled("Name", name), labeled("Tags, separated by commas", tags), preview);
  const seedBox = input("checkbox", "keep_seed");
  const hasSeed = entry.seed !== "" && entry.seed != null && Number.isFinite(Number(entry.seed));
  seedBox.checked = hasSeed && seedOn;
  if (hasSeed) {
    const row = el("div", "option-rows");
    row.append(labelCheck(seedBox, `Keep seed ${entry.seed}, to make the same take again`));
    body.append(row);
  }
  const foot = el("div", "popup-foot");
  const err = panelError();
  const write = actionButton("bookmark", entry.id ? "Save changes" : "Save");
  foot.append(err, el("p", "caption", "Saved prompts are in the Library, on every project."), write);
  dialog.append(head, body, foot);
  dialog.addEventListener("close", () => dialog.remove());
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  const save = async () => {
    try {
      const payload = { ...entry, title: name.value, tags: tags.value };
      if (!(hasSeed && seedBox.checked)) payload.seed = null;
      const result = await post("/api/prompts", payload);
      dialog.close();
      if (libraryLoaded) await loadLibraryPrompts();
      showToast(entry.id ? "Saved" : `Saved “${result.prompt.title}” to the library`);
    } catch (error) {
      err.textContent = error.message;
    }
  };
  write.addEventListener("click", save);
  for (const field of [name, tags]) {
    field.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        save();
      }
    });
  }
  document.body.append(dialog);
  dialog.showModal();
  name.focus();
  name.select();
}

$("#save-prompt").addEventListener("click", () => {
  if (!promptWords()) return;
  openSaveDialog(composerEntry(), { seedOn: form.seed.value !== "" });
});

// ── drafts ───────────────────────────────────────────────────────────────────
let draftOn = Boolean(stored("audio-studio-draft", false));

function draftModels() {
  return (studio.models || []).filter((model) => /^sm-/.test(model.name));
}

function draftModelFor(type) {
  const want = type === "sfx" ? "sm-sfx" : "sm-music";
  return draftModels().find((model) => model.name === want) || null;
}

function setDraft(on) {
  draftOn = Boolean(on) && draftModels().length > 0;
  store("audio-studio-draft", draftOn);
  paintDraft();
}

function paintDraft() {
  const toggle = $("#draft-toggle");
  const available = draftModels().length > 0 && !isSong();
  toggle.hidden = !available;
  const on = draftOn && available;
  toggle.setAttribute("aria-pressed", String(on));
  toggle.classList.toggle("is-on", on);
  if (!busy) cutLabel.textContent = "Generate";
  const note = $("#draft-note");
  const model = on ? draftModelFor(form.audio_type.value) : null;
  const notes = [];
  const missing = model && model.downloaded === false;
  if (missing) notes.push(`Drafts need the small ${form.audio_type.value === "sfx" ? "effects" : "music"} model.`);
  if (model && Number(form.duration_seconds.value) > model.max_seconds) notes.push(`Drafts stop at ${fmtLength(model.max_seconds)}.`);
  note.replaceChildren(document.createTextNode(notes.join(" ")));
  if (missing) {
    const get = el("button", "link-btn", "Download it");
    get.type = "button";
    get.addEventListener("click", () => startModelDownload(model.name));
    note.append(" ", get);
  }
  reveal(note, notes.length > 0);
}

$("#draft-toggle").addEventListener("click", () => setDraft(!draftOn));

function openFinalMenu(card) {
  const clip = card.group.active;
  const recipe = clip.remix;
  if (!recipe) return;
  const type = recipe.audio_type || clipType(clip) || "music";
  const label = clipLabel(clip);
  openMenu(card.finalBtn, [
    {
      icon: "final", label: "New takes on the full model",
      run: () => runJob("/api/generate", {
        ...recipeBody(recipe), variations: 2, title: recipe.title || label,
      }, null, "Generating"),
    },
    {
      icon: "restyle", label: "Keep this shape, full quality",
      run: () => runJob("/api/edit", {
        name: clip.name, mode: "variation", strength: 0.5, audio_type: type,
        prompt: clipPrompt(clip), title: `${recipe.title || label} (final)`,
      }, null, "Restyling"),
    },
  ]);
}

function recipeBody(recipe) {
  const fields = recipe.sound_fields || {};
  return {
    audio_type: recipe.audio_type || "music",
    prompt: recipe.prompt || (!Object.values(fields).some(Boolean) ? recipe.original_idea || "" : ""),
    sound_source: fields.source || "",
    sound_action: fields.action || "",
    sound_material: fields.material || "",
    sound_space: fields.space || "",
    duration_seconds: recipe.seconds,
    bpm: recipe.bpm,
    cfg: recipe.cfg,
    steps: recipe.steps,
    negative_prompt: recipe.negative_prompt,
  };
}

// ── models ───────────────────────────────────────────────────────────────────
let modelState = { packs: [], job: null };
let modelsDialog = null;
let modelPoll = 0;
let lastJobPhase = null;

function fmtBytes(bytes) {
  if (!bytes) return "0 MB";
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(bytes >= 10e9 ? 0 : 1)} GB`;
  return `${Math.max(1, Math.round(bytes / 1e6))} MB`;
}

function fmtEta(seconds) {
  if (seconds == null) return "";
  if (seconds < 60) return "under a minute left";
  return `about ${Math.round(seconds / 60)} min left`;
}

async function loadModels() {
  modelState = await api("/api/models");
  paintModels();
  return modelState;
}

function packOf(id) {
  return modelState.packs.find((pack) => pack.id === id);
}

function jobRunning() {
  return Boolean(modelState.job && modelState.job.running);
}

function pollModels() {
  clearTimeout(modelPoll);
  modelPoll = setTimeout(async () => {
    try {
      await loadModels();
    } catch {
      /* the studio may be restarting; try again */
    }
    if (jobRunning() || modelsDialog) pollModels();
  }, jobRunning() ? 600 : 2500);
}

async function startModelDownload(id) {
  try {
    modelState = await post(`/api/models/${id}/download`, {});
    paintModels();
    pollModels();
  } catch (error) {
    showToast(error.message);
  }
}

function paintModels() {
  const job = modelState.job;
  // The pill in the search row follows a running download anywhere in the desk.
  const pill = $("#dl-pill");
  const running = jobRunning();
  pill.hidden = !running;
  if (running) {
    const pack = packOf(job.pack);
    const pct = job.total ? Math.floor((job.done / job.total) * 100) : 0;
    $("#dl-text").textContent = job.phase === "runtime" ? "Installing…" : `${pct}%`;
    $("#dl-ring").style.setProperty("--pct", job.phase === "runtime" ? 0.15 : job.total ? job.done / job.total : 0);
    pill.title = `${pack ? pack.label : "Model"}: ${job.message}`;
  }
  // A download that just ended changes what the desk can do.
  if (job && job.phase !== lastJobPhase) {
    const ended = lastJobPhase && ["starting", "runtime", "download"].includes(lastJobPhase);
    lastJobPhase = job.phase;
    if (ended) {
      const pack = packOf(job.pack);
      if (job.phase === "done") {
        showToast(`${pack ? pack.label : "The model"} is ready`);
        notify("Download finished", `${pack ? pack.label : "The model"} is ready`);
      } else if (job.phase === "error") showToast(job.error || "The download failed");
      refreshStatus();
    }
  }
  const installed = modelState.packs.filter((pack) => pack.installed).length;
  if (modelState.packs.length) $("#models-sub").textContent = `${installed} of ${modelState.packs.length} installed`;
  if (modelsDialog) renderModelRows();
}

function paintModelNotice() {
  const medium = (studio.models || []).find((model) => model.name === "medium");
  reveal($("#medium-missing"), Boolean(medium && medium.downloaded === false));
}

function openModels() {
  closeSettings();
  if (modelsDialog) return;
  const dialog = document.createElement("dialog");
  dialog.className = "popup models-popup";
  const head = el("div", "popup-head");
  const titles = el("div", "popup-titles");
  titles.append(el("h3", null, "Models"), el("p", "popup-sub", "Download what you use; delete what you do not."));
  const close = button("popup-close", "x", "Close", { iconOnly: true });
  close.addEventListener("click", () => dialog.close());
  head.append(titles, close);
  const body = el("div", "popup-body models-body");
  body.id = "models-body";
  const foot = el("div", "popup-foot");
  foot.append(el("p", "caption", "Downloads come from Hugging Face and resume if stopped."));
  dialog.append(head, body, foot);
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    modelsDialog = null;
  });
  document.body.append(dialog);
  modelsDialog = dialog;
  dialog.showModal();
  renderModelRows();
  loadModels().catch((error) => showToast(error.message));
  pollModels();
}

function renderModelRows() {
  const body = $("#models-body");
  if (!body) return;
  if (!modelState.packs.length) {
    body.replaceChildren(el("p", "lib-empty", "Reading the models…"));
    return;
  }
  const job = modelState.job;
  body.replaceChildren(...modelState.packs.map((pack) => {
    const row = el("section", `model-row${pack.installed ? " is-installed" : ""}`);
    const top = el("div", "model-top");
    const copy = el("div", "model-copy");
    const name = el("p", "model-name", pack.label);
    if (pack.required) name.append(el("span", "take-kind", "Required"));
    if (pack.in_use) name.append(el("span", "take-kind is-on", "In use"));
    copy.append(name, el("p", "model-purpose", pack.purpose));
    const state = el("p", "model-state");
    const active = job && job.pack === pack.id && job.running;
    if (active) state.textContent = "";
    else if (pack.installed) state.textContent = `Installed · ${fmtBytes(pack.disk_bytes)} on disk`;
    else state.textContent = `Not downloaded · ${fmtBytes(pack.download_bytes)}`;
    if (job && job.pack === pack.id && job.phase === "error") {
      state.textContent = job.error;
      state.classList.add("is-error");
    } else if (job && job.pack === pack.id && job.phase === "cancelled") {
      state.textContent = `Stopped · ${fmtBytes(job.done)} kept, it resumes from there`;
    }
    copy.append(state);
    const actions = el("div", "model-actions");
    if (!pack.supported) {
      actions.append(el("span", "model-managed", "Managed by the installer"));
    } else if (active) {
      const stop = button("quiet", "x", "Stop");
      stop.addEventListener("click", async () => {
        modelState = await post(`/api/models/${pack.id}/cancel`, {});
        paintModels();
      });
      actions.append(stop);
    } else if (pack.installed) {
      if (pack.part && !pack.in_use) {
        const use = button("quiet", "keep", "Use");
        use.title = `Songs use this ${pack.part} from the next song on`;
        use.addEventListener("click", async () => {
          try {
            modelState = await post(`/api/models/${pack.id}/use`, {});
            paintModels();
            showToast(`Songs now use ${pack.label}`);
          } catch (error) {
            showToast(error.message);
          }
        });
        actions.append(use);
      }
      const remove = button("quiet model-delete", "trash", "Delete");
      remove.addEventListener("click", () => confirmDelete(pack));
      actions.append(remove);
    } else {
      const get = actionButton("save", "Download");
      get.disabled = jobRunning();
      if (get.disabled) get.title = "One download at a time";
      get.addEventListener("click", () => startModelDownload(pack.id));
      actions.append(get);
    }
    top.append(copy, actions);
    row.append(top);
    if (active) {
      const bar = el("div", "model-bar");
      const fill = el("span");
      const fraction = job.phase === "download" && job.total ? job.done / job.total : null;
      bar.classList.toggle("is-indeterminate", fraction == null);
      if (fraction != null) fill.style.width = `${(fraction * 100).toFixed(1)}%`;
      bar.append(fill);
      const detail = el("p", "model-progress");
      if (job.phase === "download" && job.total) {
        const parts = [`${fmtBytes(job.done)} of ${fmtBytes(job.total)}`];
        if (job.speed) parts.push(`${(job.speed / 1e6).toFixed(1)} MB/s`);
        if (job.eta != null) parts.push(fmtEta(job.eta));
        detail.textContent = parts.join(" · ");
      } else {
        detail.textContent = job.message || "Starting…";
      }
      row.append(bar, detail);
    }
    return row;
  }));
}

function confirmDelete(pack) {
  const dialog = document.createElement("dialog");
  dialog.className = "popup confirm-popup";
  const body = el("div", "popup-body");
  body.append(el("h3", "confirm-title", `Delete ${pack.label}?`));
  if (pack.required) {
    body.append(el("p", "confirm-warn",
      "The studio stops working without it: generating, editing, remixing and making finals all need this model. "
      + `To use the studio again you have to download it again (${fmtBytes(packOf(pack.id)?.download_bytes || 6.9e9)}).`));
  } else {
    body.append(el("p", "confirm-text", "You can download it again at any time."));
  }
  body.append(el("p", "confirm-text", `Frees about ${fmtBytes(pack.disk_bytes)}. Takes you made stay on the reel.`));
  const foot = el("div", "popup-foot");
  const cancel = el("button", "quiet", "Cancel");
  cancel.type = "button";
  cancel.addEventListener("click", () => dialog.close());
  const go = actionButton("trash", pack.required ? "Delete anyway" : "Delete");
  go.classList.add("is-danger");
  go.addEventListener("click", async () => {
    go.disabled = true;
    try {
      const result = await post(`/api/models/${pack.id}/delete`, {});
      modelState = result;
      dialog.close();
      paintModels();
      await refreshStatus();
      showToast(`${pack.label} deleted · ${fmtBytes(result.freed)} freed`);
    } catch (error) {
      go.disabled = false;
      showToast(error.message);
    }
  });
  foot.append(cancel, go);
  dialog.append(body, foot);
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
  cancel.focus();
}

$("#open-models").addEventListener("click", openModels);
$("#dl-pill").addEventListener("click", openModels);
$("#medium-download").addEventListener("click", () => {
  startModelDownload("medium");
  openModels();
});
$("#song-install-btn").addEventListener("click", () => {
  startModelDownload("ace-step");
  openModels();
});

// ── import ───────────────────────────────────────────────────────────────────
const AUDIO_FILE = /\.(wav|flac|ogg|oga|mp3|aif|aiff|aifc|caf|m4a|aac|opus|w64)$/i;

async function importFiles(files) {
  const list = [...files].filter((file) => file.type.startsWith("audio/") || AUDIO_FILE.test(file.name));
  if (!list.length) {
    showToast("Those are not audio files.");
    return;
  }
  const names = new Set();
  const failed = [];
  for (const [index, file] of list.entries()) {
    showToast(list.length > 1 ? `Importing ${index + 1} of ${list.length}…` : `Importing ${file.name}…`);
    try {
      const result = await api(`/api/import?name=${encodeURIComponent(file.name)}`, {
        method: "POST",
        headers: { "Content-Type": "application/octet-stream" },
        body: file,
      });
      names.add(result.name);
    } catch (error) {
      failed.push(`${file.name}: ${error.message}`);
    }
  }
  if (names.size) await loadLibrary(names);
  if (failed.length) showToast(failed.length === 1 ? failed[0] : `${failed.length} files were not imported. ${failed[0]}`);
  else showToast(names.size === 1 ? "Imported. Edit, extend or export it like any take." : `Imported ${names.size} files`);
}

$("#import-btn").addEventListener("click", () => $("#import-file").click());
$("#import-file").addEventListener("change", (event) => {
  const files = event.target.files;
  if (files && files.length) importFiles([...files]);
  event.target.value = "";
});

const reelEl = $(".reel");
const dropZone = $("#drop-zone");
let dragDepth = 0;
const carriesFiles = (event) => [...(event.dataTransfer?.types || [])].includes("Files");
reelEl.addEventListener("dragenter", (event) => {
  if (!carriesFiles(event)) return;
  event.preventDefault();
  dragDepth += 1;
  dropZone.hidden = false;
});
reelEl.addEventListener("dragover", (event) => {
  if (!carriesFiles(event)) return;
  event.preventDefault();
  event.dataTransfer.dropEffect = "copy";
});
reelEl.addEventListener("dragleave", (event) => {
  if (!carriesFiles(event)) return;
  dragDepth = Math.max(0, dragDepth - 1);
  if (!dragDepth) dropZone.hidden = true;
});
reelEl.addEventListener("drop", (event) => {
  if (!carriesFiles(event)) return;
  event.preventDefault();
  dragDepth = 0;
  dropZone.hidden = true;
  importFiles(event.dataTransfer.files);
});
// A file dropped anywhere else must not replace the desk with the file itself.
window.addEventListener("dragover", (event) => event.preventDefault());
window.addEventListener("drop", (event) => event.preventDefault());

$("#ideas-toggle").addEventListener("click", () => {
  if ($("#ideas-pop").hidden) openIdeas();
  else closeIdeas();
});
document.addEventListener("pointerdown", (event) => {
  if (!event.target.closest("#ideas-pop, #ideas-toggle")) closeIdeas();
  if (!event.target.closest("#settings-pop, #settings-toggle")) closeSettings();
  if (openMenuEl && !event.target.closest(".menu") && event.target !== openMenuEl.anchor
      && !openMenuEl.anchor.contains(event.target)) closeMenu();
});

// ── status ───────────────────────────────────────────────────────────────────
function modelName(label) {
  const dit = (label || "").split(" + ")[0];
  return { medium: "Medium model", "sm-music": "Small music model", "sm-sfx": "Small effects model" }[dit]
    || (dit ? `${dit} model` : "Model");
}

function setLamp(state) {
  const name = modelName(state.model);
  for (const dot of [bulb, $("#lamp-bulb")]) {
    dot.classList.toggle("is-warm", state.loaded && !state.busy);
    dot.classList.toggle("is-cutting", state.busy);
  }
  let word = "asleep";
  if (state.busy) word = "working";
  else if (state.loaded) word = "ready";
  lampLabel.textContent = `${name} · ${word}`;
  $("#lamp-sub").textContent = state.busy
    ? "A job is running."
    : state.loaded
      ? "In memory. It unloads itself after a while without use."
      : "Loads with the next take.";
  $("#settings-toggle").title = `Settings · ${name} ${word}`;
  sleepBtn.disabled = !state.loaded || state.busy;
  if (state.output_dir) {
    const home = state.output_dir.match(/^\/Users\/[^/]+/);
    $("#out-dir").textContent = home ? `~${state.output_dir.slice(home[0].length)}` : state.output_dir;
    $("#out-dir").title = state.output_dir;
  }
}

async function refreshStatus() {
  try {
    const state = await api("/api/status");
    studio = state;
    setLamp(state);
    paintDraft();
    paintSongInstall();
    paintModelNotice();
    $("#show-folder-label").textContent = state.platform === "darwin" ? "Show in Finder" : "Open";
    return state;
  } catch {
    lampLabel.textContent = "Studio not answering";
    $("#lamp-sub").textContent = "Is the studio still running?";
    bulb.classList.remove("is-warm", "is-cutting");
    return null;
  }
}

async function loadLibrary(fresh) {
  const data = await api("/api/library");
  clips = data.clips || [];
  groups = buildGroups(clips);
  if (fresh && fresh.size) {
    const hit = groups.find((group) => group.clips.some((clip) => fresh.has(clip.name)));
    if (hit) {
      openKey = hit.key;
      if (filterType !== "all" && !groupMatches(hit)) setFilter("all", { render: false });
    }
  }
  renderReel(fresh);
}

function setFilter(value, { render = true } = {}) {
  filterType = value;
  $$("#filter button").forEach((node) => {
    const on = node.dataset.filter === value;
    node.classList.toggle("is-on", on);
    node.setAttribute("aria-pressed", String(on));
  });
  store("audio-studio-filter", value);
  if (render) renderReel();
}

// ── wiring ───────────────────────────────────────────────────────────────────
function typing(target) {
  return target instanceof Element && target.closest("input, textarea, select, [contenteditable='true']");
}

function inside(target, selector) {
  return target instanceof Element && target.closest(selector);
}

document.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.metaKey || event.ctrlKey) && !event.altKey && !event.shiftKey && !event.repeat) {
    if (document.querySelector("dialog[open]")) return;
    event.preventDefault();
    if (!busy) form.requestSubmit();
    return;
  }
  if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
  if (document.querySelector("dialog[open]") || typing(event.target)) return;
  if (event.key === "Escape") {
    closeMenu();
    closeIdeas();
    closeSettings();
    return;
  }
  const card = openKey ? cards.get(openKey) : null;
  if (event.key === "/") {
    event.preventDefault();
    $("#search").focus();
  } else if (event.key === " " && !inside(event.target, "button")) {
    event.preventDefault();
    const target = card || visibleCards()[0];
    if (target) {
      openCard(target.group.key, { scroll: false });
      togglePlay(target);
    }
  } else if (event.key === "ArrowDown" || event.key === "j") {
    if (inside(event.target, ".wave-hit, .span-handle")) return;
    event.preventDefault();
    moveOpen(1);
  } else if (event.key === "ArrowUp" || event.key === "k") {
    if (inside(event.target, ".wave-hit, .span-handle")) return;
    event.preventDefault();
    moveOpen(-1);
  } else if (/^[1-4]$/.test(event.key) && card) {
    const clip = card.group.clips[Number(event.key) - 1];
    if (clip) setActive(card, clip);
  } else if (event.key === "l") {
    setLoop(!player.loop);
  } else if (event.key === "s" && card) {
    toggleStar(card);
  }
});

form.addEventListener("submit", (event) => {
  event.preventDefault();
  errorEl.textContent = "";
  if (isSong()) {
    const data = formData();
    runJob("/api/song", {
      prompt: data.prompt, lyrics: data.lyrics, instrumental: Boolean(data.instrumental),
      vocal_language: data.vocal_language, duration_seconds: data.duration_seconds, bpm: data.bpm,
      variations: data.variations, seed: data.seed, title: data.title,
    }, errorEl, "Writing the song");
    return;
  }
  const body = generateBody();
  const draft = draftOn ? draftModelFor(body.audio_type) : null;
  if (draft) body.model = draft.name;
  runJob("/api/generate", body, errorEl, draft ? "Drafting" : "Generating");
});

form.addEventListener("input", (event) => {
  if (event.target.closest(".composer, .types")) schedulePreview();
});
form.querySelectorAll("input[name='audio_type']").forEach((radio) => radio.addEventListener("change", syncType));
form.duration_seconds.addEventListener("input", () => {
  durationTouched = true;
  paintDraft();
});
form.seed.addEventListener("input", () => {
  if (remixFrom) $("#remix-seed").checked = form.seed.value !== "" && Number(form.seed.value) === remixFrom.seed;
});

$("#show-folder").addEventListener("click", () => {
  post("/api/reveal", {}).catch((error) => showToast(error.message));
});
sleepBtn.addEventListener("click", async () => {
  try {
    await post("/api/unload", {});
    await refreshStatus();
    showToast("Model unloaded. It loads again with the next take.");
  } catch (error) {
    showToast(error.message);
  }
});

let searchTimer = 0;
$("#search").addEventListener("input", (event) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    query = event.target.value;
    renderReel();
  }, 120);
});
$("#search").addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    event.target.value = "";
    query = "";
    renderReel();
    event.target.blur();
  }
});
$("#filter").addEventListener("click", (event) => {
  const node = event.target.closest("button");
  if (node) setFilter(node.dataset.filter);
});

$("#deck-play").addEventListener("click", () => {
  if (!playingName) return;
  if (player.paused) player.play().catch(() => syncPlaying());
  else player.pause();
});
$("#deck-title").addEventListener("click", () => {
  const group = playingName ? findGroupOf(playingName) : null;
  if (group && cards.has(group.key)) openCard(group.key);
});
$("#deck-loop").addEventListener("click", () => setLoop(!player.loop));
$("#deck-volume").addEventListener("input", (event) => {
  player.volume = Number(event.target.value);
  store("audio-studio-volume", player.volume);
});

player.addEventListener("play", syncPlaying);
player.addEventListener("pause", syncPlaying);
player.addEventListener("ended", syncPlaying);
player.addEventListener("timeupdate", () => {
  const group = playingName ? findGroupOf(playingName) : null;
  const card = group ? cards.get(group.key) : null;
  if (card) drawCard(card);
  paintDeck();
});

let resizeFrame = 0;
window.addEventListener("resize", () => {
  cancelAnimationFrame(resizeFrame);
  resizeFrame = requestAnimationFrame(() => {
    redrawAll();
    $$(".combo textarea").forEach(fitField);
  });
});
window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", redrawAll);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) document.title = "Audio Studio";
});
window.addEventListener("focus", () => { document.title = "Audio Studio"; });

// ── start ────────────────────────────────────────────────────────────────────
player.volume = Number(stored("audio-studio-volume", 1)) || 1;
$("#deck-volume").value = String(player.volume);
setLoop(Boolean(stored("audio-studio-loop", false)));
setFilter(stored("audio-studio-filter", "all"), { render: false });
applyTheme(stored("audio-studio-theme", null), { save: false });
buildChips();
buildCombos();
buildStarterChips();
syncType();

(async () => {
  const [state] = await Promise.all([
    refreshStatus(),
    loadLibrary().catch((error) => { countEl.textContent = error.message; }),
    loadModels().then(() => { if (jobRunning()) pollModels(); }).catch(() => { /* older studio */ }),
  ]);
  let pending = null;
  try { pending = JSON.parse(sessionStorage.getItem(JOB_KEY) || "null"); } catch { pending = null; }
  const running = state && state.running;
  if (running || pending) {
    const id = running || pending.id;
    const label = pending && pending.id === id ? pending.label : "Working";
    setBusy(true);
    try {
      await watchJob(id, label);
      await loadLibrary();
    } catch (error) {
      errorEl.textContent = friendly(error.message);
    } finally {
      sessionStorage.removeItem(JOB_KEY);
      hideJob();
      setBusy(false);
      refreshStatus();
    }
  }
})();
