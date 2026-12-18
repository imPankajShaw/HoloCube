// HoloCube phone page
const $ = (id) => document.getElementById(id);
const ui = new WebUI();
let state = null;
let maxFrames = 29;

// ---------- connection + state ----------
ui.on_connect(() => {
  $('conn').textContent = 'connected';
  $('conn').className = 'pill on';
  ui.send_message('get_state');
});
ui.on_disconnect(() => {
  $('conn').textContent = 'offline';
  $('conn').className = 'pill off';
});
ui.on_message('get_state_response', applyState);
ui.on_message('state', applyState);
ui.on_message('toast', (d) => toast(d.msg));
ui.on_message('error', (d) => toast(String(d)));

function applyState(s) {
  state = s;
  for (const [mode, on] of Object.entries(s.modes)) {
    const cb = document.querySelector(`[data-toggle="${mode}"]`);
    if (cb) cb.checked = on;
    const card = document.querySelector(`.card[data-mode="${mode}"]`);
    if (card) card.classList.toggle('on', on);
  }
  const st = s.settings;
  $('s-brightness').value = st.brightness;
  $('s-rotate').value = st.rotate_s;
  for (const k of ['flip_tb', 'flip_lr', 'invert']) $('s-' + k).checked = st[k];
  $('s-style').value = st.style;
  $('s-threshold').value = st.threshold;
  $('s-threshold-val').textContent = st.threshold ? st.threshold : 'auto';
  if (document.activeElement !== $('text-value')) $('text-value').value = s.text.value;
  $('text-size').value = String(s.text.size);
  $('lyr-fx').value = st.lyrics_fx || 'notes';
  $('s-leds').checked = st.leds !== false;
  renderShapes(s);
  $('c-style').value = st.clock_style || 'switch';
  if (document.activeElement !== $('c-city')) $('c-city').value = st.clock_city || '';
  $('c-seconds').checked = st.clock_seconds !== false;
  $('c-24h').checked = st.clock_24h !== false;
  $('c-unit').value = st.temp_unit || 'c';
  $('c-spin').value = st.clock_spin || 'holo';
  $('c-spin-fps').value = String(st.spin_fps || 12);
  const w = s.weather || {};
  $('c-weather').textContent = w.temp ? `Now ${w.temp}${w.place ? ' in ' + w.place : ''} (open-meteo.com, every 15 min)`
    : w.error ? `Temperature not available yet: ${w.error}` : 'Getting the outside temperature from open-meteo.com…';
  // the clock uses this phone's time zone
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
  if (tz && st.tz !== tz) ui.send_message('set_settings', { tz });
  $('s-led_brightness').value = st.led_brightness ?? 7;
  $('anim-fps').value = s.anim_fps;
  $('anim-fps-val').textContent = s.anim_fps + ' fps';
  maxFrames = Math.max(1, (s.max_frames || 30) - 1);
  $('anim-max').textContent = maxFrames;
  $('s-info').textContent = `Live speed: ${s.live_fps ?? '?'} frames/s · animation memory: ${maxFrames} frames` +
    (s.anim_frames ? ` · current animation: ${s.anim_frames} frames` : '');
}

let toastTimer;
function toast(msg) {
  const t = $('toast');
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.hidden = true), 2500);
}

// ---------- mode toggles ----------
document.querySelectorAll('[data-toggle]').forEach((cb) =>
  cb.addEventListener('change', () => ui.send_message('set_mode', { mode: cb.dataset.toggle, enabled: cb.checked }))
);

// ---------- text ----------
// Live: what you type shows on the cube as you type (sent at most ~7 times a second).
let textTimer = null, lastTextSend = 0;
function sendText(live) {
  clearTimeout(textTimer);
  textTimer = null;
  lastTextSend = Date.now();
  ui.send_message('set_text', { text: $('text-value').value, size: Number($('text-size').value), live });
}
$('text-value').addEventListener('input', () => {
  const wait = 150 - (Date.now() - lastTextSend);
  if (wait <= 0) sendText(true);
  else if (!textTimer) textTimer = setTimeout(() => sendText(true), wait);
});
$('text-size').addEventListener('change', () => sendText(true));
$('text-send').addEventListener('click', () => sendText(false));

// ---------- helpers ----------
function loadImage(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = reject;
    img.src = URL.createObjectURL(file);
  });
}
function readDataURL(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result);
    r.onerror = reject;
    r.readAsDataURL(file);
  });
}
// Draw a source into a square canvas, cropped to fill ("cover") or fitted ("contain").
function toSquare(src, sw, sh, size, mode = 'contain') {
  const c = document.createElement('canvas');
  c.width = c.height = size;
  const g = c.getContext('2d');
  g.fillStyle = '#000';
  g.fillRect(0, 0, size, size);
  const scale = mode === 'cover' ? Math.max(size / sw, size / sh) : Math.min(size / sw, size / sh);
  const w = sw * scale, h = sh * scale;
  g.drawImage(src, (size - w) / 2, (size - h) / 2, w, h);
  return c;
}

// ---------- image ----------
$('image-file').addEventListener('change', async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  if (file.type === 'image/gif') toast('Tip: put animated GIFs in Animation to see them move');
  try {
    const img = await loadImage(file);
    const c = toSquare(img, img.naturalWidth, img.naturalHeight, 256);
    ui.send_message('set_image', { data: c.toDataURL('image/jpeg', 0.9) });
    toast('Sending image…');
  } catch {
    toast('Could not open that image');
  }
});

// ---------- animation / video ----------
$('anim-fps').addEventListener('input', () => ($('anim-fps-val').textContent = $('anim-fps').value + ' fps'));
$('anim-fps').addEventListener('change', () => ui.send_message('set_anim_fps', { fps: Number($('anim-fps').value) }));

$('anim-file').addEventListener('change', async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  if (file.type === 'image/gif') {
    toast('Sending GIF…');
    ui.send_message('set_animation', { gif: await readDataURL(file) });
    return;
  }
  try {
    const frames = await videoFrames(file, Number($('anim-fps').value), maxFrames);
    toast(`Sending ${frames.length} frames…`);
    ui.send_message('set_animation', { frames, fps: Number($('anim-fps').value) });
  } catch (err) {
    toast('Could not read that video: ' + err);
  }
});

async function videoFrames(file, fps, limit) {
  const v = document.createElement('video');
  v.muted = true;
  v.playsInline = true;
  v.preload = 'auto';
  v.src = URL.createObjectURL(file);
  await new Promise((res, rej) => { v.onloadeddata = res; v.onerror = () => rej('unsupported format'); v.load(); });
  const length = Math.min(v.duration || 1, limit / fps);
  const count = Math.max(1, Math.min(limit, Math.floor(length * fps)));
  const prog = $('anim-progress');
  prog.hidden = false;
  prog.max = count;
  const frames = [];
  for (let i = 0; i < count; i++) {
    v.currentTime = i / fps;
    await new Promise((res) => (v.onseeked = res));
    frames.push(toSquare(v, v.videoWidth, v.videoHeight, 118, 'cover').toDataURL('image/jpeg', 0.85));
    prog.value = i + 1;
  }
  prog.hidden = true;
  URL.revokeObjectURL(v.src);
  return frames;
}

// ---------- drawing ----------
const pad = $('pad');
const pg = pad.getContext('2d');
pg.fillStyle = '#000';
pg.fillRect(0, 0, pad.width, pad.height);
pg.lineCap = pg.lineJoin = 'round';
let drawing = false, last = null, erasing = false, lastSend = 0, sendTimer = null;

function padPoint(e) {
  const r = pad.getBoundingClientRect();
  return { x: ((e.clientX - r.left) / r.width) * pad.width, y: ((e.clientY - r.top) / r.height) * pad.height };
}
function sendPad() {
  clearTimeout(sendTimer);
  lastSend = Date.now();
  ui.send_message('set_drawing', { data: pad.toDataURL('image/png') });
}
function sendPadSoon() {
  if (Date.now() - lastSend > 400) sendPad();
  else { clearTimeout(sendTimer); sendTimer = setTimeout(sendPad, 400); }
}
pad.addEventListener('pointerdown', (e) => {
  drawing = true;
  last = padPoint(e);
  pad.setPointerCapture(e.pointerId);
  pg.fillStyle = erasing ? '#000' : '#fff';
  pg.beginPath();
  pg.arc(last.x, last.y, Number($('pen-size').value) / 2, 0, Math.PI * 2);
  pg.fill();
});
pad.addEventListener('pointermove', (e) => {
  if (!drawing) return;
  const p = padPoint(e);
  pg.strokeStyle = erasing ? '#000' : '#fff';
  pg.lineWidth = Number($('pen-size').value);
  pg.beginPath();
  pg.moveTo(last.x, last.y);
  pg.lineTo(p.x, p.y);
  pg.stroke();
  last = p;
  sendPadSoon();
});
const endStroke = () => { if (drawing) { drawing = false; sendPad(); } };
pad.addEventListener('pointerup', endStroke);
pad.addEventListener('pointercancel', endStroke);
$('pen').addEventListener('click', () => { erasing = false; $('pen').classList.add('sel'); $('eraser').classList.remove('sel'); });
$('eraser').addEventListener('click', () => { erasing = true; $('eraser').classList.add('sel'); $('pen').classList.remove('sel'); });
$('pad-clear').addEventListener('click', () => { pg.fillStyle = '#000'; pg.fillRect(0, 0, pad.width, pad.height); sendPad(); });

// ---------- lyrics ----------
const player = $('player');
let lyrics = [];     // [{t: seconds, line}]
let lyricIndex = -1;

function parseLRC(text) {
  const out = [];
  for (const raw of text.split(/\r?\n/)) {
    const stamps = [...raw.matchAll(/\[(\d+):(\d+(?:[.:]\d+)?)\]/g)];
    if (!stamps.length) continue;
    const line = raw.replace(/\[[^\]]*\]/g, '').trim();
    for (const m of stamps) out.push({ t: Number(m[1]) * 60 + Number(m[2].replace(':', '.')), line });
  }
  return out.sort((a, b) => a.t - b.t);
}
function setLyrics(text) {
  lyrics = parseLRC(text);
  lyricIndex = -1;
  updatePlayButton();
  toast(lyrics.length ? `Loaded ${lyrics.length} lyric lines` : 'No timed lines found (need [mm:ss.xx] stamps)');
}
// ---- where the song comes from: a file on the phone, or YouTube ----
let source = 'file';
let yt = null, ytReady = false;
// "Other app": the board runs the lyrics clock; the page only mirrors it.
const ext = { running: false, started: false, position: 0, at: 0 };
const song = {
  time: () => source === 'yt' ? (ytReady ? yt.getCurrentTime() : 0)
    : source === 'ext' ? ext.position + (ext.running ? (performance.now() - ext.at) / 1000 : 0)
    : player.currentTime,
  duration: () => (source === 'yt' ? (ytReady ? yt.getDuration() : NaN) : source === 'ext' ? NaN : player.duration),
  playing: () => source === 'yt' ? ytReady && yt.getPlayerState() === 1
    : source === 'ext' ? ext.running
    : !player.paused && !player.ended,
};
function extUpdate(st) {
  if (!st) return;
  ext.running = st.running;
  ext.started = st.running || st.position > 0;
  ext.position = st.position;
  ext.at = performance.now();
  if (typeof st.offset === 'number') {
    $('lrc-offset').value = st.offset;
    $('lrc-offset-val').textContent = Number(st.offset).toFixed(1) + ' s';
  }
}
ui.on_message('lyrics_timer_response', extUpdate);
// re-check the board's clock every few seconds (and when you come back to the page)
setInterval(() => { if (source === 'ext' && ext.started) ui.send_message('lyrics_timer', { action: 'status' }); }, 4000);
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && source === 'ext' && ext.started) ui.send_message('lyrics_timer', { action: 'status' });
});
setInterval(() => {
  if (source !== 'ext') return;
  const t = Math.max(0, song.time());
  $('ext-clock').textContent = `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;
  if (ext.running) sendLyric(false);
}, 250);
function setSource(src) {
  source = src;
  $('src-file').classList.toggle('sel', src === 'file');
  $('src-yt').classList.toggle('sel', src === 'yt');
  $('src-ext').classList.toggle('sel', src === 'ext');
  $('ext-box').hidden = src !== 'ext';
  $('file-box').hidden = src !== 'file';
  player.hidden = src !== 'file';
  $('yt-box').hidden = src !== 'yt';
  if (src !== 'file') player.pause();
  if (src !== 'yt' && ytReady) yt.pauseVideo();
  if (src !== 'ext' && ext.started) { ui.send_message('lyrics_timer', { action: 'stop' }); ext.running = ext.started = false; }
  songLoaded = src === 'ext' ? true : src === 'yt' ? ytReady && yt.getDuration() > 0 : !!player.src;
  updatePlayButton();
}
$('src-file').addEventListener('click', () => setSource('file'));
$('src-yt').addEventListener('click', () => setSource('yt'));
$('src-ext').addEventListener('click', () => setSource('ext'));

$('song-file').addEventListener('change', (e) => {
  const f = e.target.files[0];
  if (!f) return;
  player.src = URL.createObjectURL(f);
  songLoaded = true;
  updatePlayButton();
  if (!$('lrc-query').value) $('lrc-query').value = f.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ');
});

function youtubeId(text) {
  const t = text.trim();
  if (/^[\w-]{11}$/.test(t)) return t;
  try {
    const u = new URL(t);
    if (u.hostname.includes('youtu.be')) return u.pathname.slice(1, 12);
    if (u.searchParams.get('v')) return u.searchParams.get('v');
    const m = u.pathname.match(/\/(?:shorts|embed|live)\/([\w-]{11})/);
    if (m) return m[1];
  } catch {}
  return null;
}
let ytApi = null;
function loadYouTubeApi() {
  if (!ytApi) {
    ytApi = new Promise((resolve) => {
      window.onYouTubeIframeAPIReady = resolve;
      const sc = document.createElement('script');
      sc.src = 'https://www.youtube.com/iframe_api';
      document.head.appendChild(sc);
    });
  }
  return ytApi;
}
// Load: a link plays directly; words search YouTube (needs a key) and play the top result.
const YT_KEY = 'holocube.ytkey';
$('yt-key').value = localStorage.getItem(YT_KEY) || '';
$('yt-key-save').addEventListener('click', () => {
  localStorage.setItem(YT_KEY, $('yt-key').value.trim());
  $('yt-key-box').open = false;
  toast('Key saved on this phone');
});
$('yt-url').addEventListener('keydown', (e) => { if (e.key === 'Enter') $('yt-load').click(); });
$('yt-load').addEventListener('click', async () => {
  const text = $('yt-url').value.trim();
  if (!text) return toast('Type a song name or paste a link');
  const id = youtubeId(text);
  if (id) return playVideo(id, '');
  const key = localStorage.getItem(YT_KEY);
  if (!key) {
    $('yt-key-box').open = true;
    return toast('To search by name, add a YouTube key first (or paste a link)');
  }
  $('yt-results').textContent = 'Searching YouTube…';
  try {
    const url = 'https://www.googleapis.com/youtube/v3/search?' + new URLSearchParams({
      part: 'snippet', type: 'video', videoEmbeddable: 'true', videoSyndicated: 'true', maxResults: '8', q: text, key,
    });
    const r = await fetch(url);
    const d = await r.json();
    if (d.error) throw new Error(d.error.message);
    ytQueue = (d.items || []).map((it) => ({ id: it.id.videoId, title: decodeHtml(it.snippet.title) }));
    showVideoResults(d.items || []);
    if (ytQueue.length) playVideo(ytQueue[0].id, ytQueue[0].title);
    else $('yt-results').textContent = 'No playable videos found. Try "Other app" to play it in the YouTube or Spotify app.';
  } catch (err) {
    $('yt-results').textContent = 'YouTube search failed: ' + err.message;
  }
});
function decodeHtml(t) { const e = document.createElement('textarea'); e.innerHTML = t; return e.value; }
function showVideoResults(items) {
  const box = $('yt-results');
  box.textContent = '';
  items.forEach((it) => {
    const b = document.createElement('button');
    b.className = 'vid';
    b.innerHTML = '<img alt=""><span><b></b><small></small></span>';
    b.querySelector('img').src = it.snippet.thumbnails?.default?.url || '';
    b.querySelector('b').textContent = decodeHtml(it.snippet.title);
    b.querySelector('small').textContent = decodeHtml(it.snippet.channelTitle);
    b.addEventListener('click', () => playVideo(it.id.videoId, decodeHtml(it.snippet.title)));
    box.appendChild(b);
  });
}

let autoLyrics = false;
let ytQueue = [], ytCurrent = null;
async function playVideo(id, title) {
  ytCurrent = id;
  await loadYouTubeApi();
  // Show the lyrics on the cube as soon as the song plays
  ui.send_message('set_mode', { mode: 'lyrics', enabled: true });
  $('lrc-query').value = '';
  lyrics = []; lyricIndex = -1;
  songLoaded = false; updatePlayButton();
  if (yt) { ytReady = false; yt.cueVideoById(id); }
  else {
    yt = new YT.Player('yt-player', {
      videoId: id,
      playerVars: { playsinline: 1, rel: 0, autoplay: 0, origin: location.origin },
      events: {
        onReady: () => { ytReady = true; },
        onStateChange: (e) => {
          ytReady = true;
          if (e.data === YT.PlayerState.CUED) { songLoaded = true; updatePlayButton(); }
          if (e.data === YT.PlayerState.PLAYING) { songLoaded = true; updatePlayButton(); sendLyric(true); startTick(); }
          else if (e.data === YT.PlayerState.PAUSED || e.data === YT.PlayerState.ENDED) sendLyric(true);
        },
        onError: (e) => {
          // Blocked outside YouTube: quietly try the next search result
          const i = ytQueue.findIndex((v) => v.id === ytCurrent);
          if (i >= 0 && i + 1 < ytQueue.length) {
            toast('That video is blocked here, trying the next one…');
            playVideo(ytQueue[i + 1].id, ytQueue[i + 1].title);
          } else {
            toast('This video can\'t be played outside YouTube. Try "Other app" to play it in the YouTube or Spotify app.');
          }
        },
      },
    });
  }
  // Wait for the video's title and length, then find and pick lyrics automatically
  for (let i = 0; i < 40 && !(ytReady && yt.getDuration() > 0); i++) await new Promise((r) => setTimeout(r, 250));
  if (ytReady && yt.getDuration() > 0) { songLoaded = true; updatePlayButton(); }
  if (!title && yt.getVideoData) title = yt.getVideoData().title || '';
  $('lrc-query').value = cleanTitle(title);
  if ($('lrc-query').value) { autoLyrics = true; $('lrc-find').click(); }
}
function cleanTitle(title) {
  return title.replace(/\(.*?\)|\[.*?\]|\b(?:official|video|audio|lyrics?|lyrical|full song|title song|song|hd|4k|1080p)\b|\|.*$/gi, ' ')
    .replace(/[-–—:]+/g, ' ').replace(/\s+/g, ' ').trim();
}

$('lrc-find').addEventListener('click', () => {
  const q = $('lrc-query').value.trim();
  if (!q) return toast('Type a song name first');
  $('lrc-results').textContent = 'Searching…';
  ui.send_message('find_lyrics', { q });
});
ui.on_message('find_lyrics_response', (d) => {
  const box = $('lrc-results');
  box.textContent = '';
  const auto = autoLyrics;
  autoLyrics = false;
  if (d.error) { box.textContent = d.error; return; }
  const songLen = isFinite(song.duration()) && song.duration() > 0 ? song.duration() : null;
  if (auto && d.results.length) {
    // pick the version whose length is closest to the song
    let best = d.results[0];
    if (songLen) best = d.results.reduce((a, b) => (Math.abs(b.duration - songLen) < Math.abs(a.duration - songLen) ? b : a));
    $('lrc-text').value = best.lrc;
    setLyrics(best.lrc);
    const note = document.createElement('p');
    note.className = 'hint';
    note.textContent = `Lyrics picked automatically: ${best.track} — ${best.artist}. Wrong ones? Tap another below.`;
    box.appendChild(note);
  }
  d.results.forEach((r) => {
    const b = document.createElement('button');
    const close = songLen && Math.abs(songLen - r.duration) <= 3 ? ' ✓ matches your song length' : '';
    b.innerHTML = `<b></b><small></small>`;
    b.querySelector('b').textContent = `${r.track} — ${r.artist}`;
    b.querySelector('small').textContent = `${r.album ? r.album + ' · ' : ''}${fmtTime(r.duration)}${close}`;
    b.addEventListener('click', () => {
      $('lrc-text').value = r.lrc;
      setLyrics(r.lrc);
      box.textContent = `Using: ${r.track} — ${r.artist}`;
    });
    box.appendChild(b);
  });
});
$('lrc-file').addEventListener('change', async (e) => {
  const f = e.target.files[0];
  if (f) setLyrics(await f.text());
});
$('lrc-text').addEventListener('change', () => setLyrics($('lrc-text').value));
$('lrc-offset').addEventListener('input', () => { $('lrc-offset-val').textContent = Number($('lrc-offset').value).toFixed(1) + ' s'; sendLyric(true); });
$('lrc-offset').addEventListener('change', () => {
  if (source === 'ext' && ext.started) ui.send_message('lyrics_timer', { action: 'offset', offset: Number($('lrc-offset').value) });
});

function currentLyric() {
  const t = song.time() + Number($('lrc-offset').value) + DISPLAY_LAG;
  let i = -1;
  for (let k = 0; k < lyrics.length && lyrics[k].t <= t; k++) i = k;
  return i;
}
function sendLyric(force) {
  if (source === 'ext') { const i = currentLyric(); $('lrc-now').textContent = i >= 0 ? lyrics[i].line : '♪'; return; }
  const i = currentLyric();
  if (i === lyricIndex && !force) return;
  lyricIndex = i;
  const line = i >= 0 ? lyrics[i].line : '';
  $('lrc-now').textContent = line || '♪';
  ui.send_message('lyrics', { line: line || '♪', playing: song.playing() });
}
// Check the song position 10 times a second (keeps going even if the phone
// slows down screen animations).
let tickTimer = null;
function startTick() {
  if (tickTimer) return;
  tickTimer = setInterval(() => {
    if (song.playing()) sendLyric(false);
    else { clearInterval(tickTimer); tickTimer = null; sendLyric(true); }
  }, 100);
}

// ---- Play button: only active when a song and lyrics are both ready ----
let songLoaded = false;
// The cube shows a new line about a quarter second after it is sent,
// so lines are sent this much early.
const DISPLAY_LAG = 0.25;
function updatePlayButton() {
  const ready = songLoaded && lyrics.length > 0;
  $('lyr-play').disabled = !ready;
  $('lyr-tap').disabled = !ready;
  $('lyr-status').textContent = ready
    ? (source === 'ext' ? 'Ready. Press Start at the same moment you start the song in your music app.'
      : 'Ready. Press Play to start the song and the lyrics together.')
    : !songLoaded ? 'Choose a song first.' : 'Now choose lyrics (Find lyrics, a .lrc file, or paste).';
}
$('lyr-play').addEventListener('click', () => {
  if (source === 'ext') {
    const action = ext.running ? 'pause' : ext.started ? 'resume' : 'start';
    ui.send_message('lyrics_timer', { action, lines: lyrics, offset: Number($('lrc-offset').value) });
    return;
  }
  if (song.playing()) {
    if (source === 'yt') yt.pauseVideo(); else player.pause();
    return;
  }
  ui.send_message('set_mode', { mode: 'lyrics', enabled: true });
  lyricIndex = -2;
  if (source === 'yt') { yt.seekTo(0, true); yt.playVideo(); }
  else { startLevels(); player.currentTime = 0; player.play(); }
  startTick();
});
// Tap when the first line is actually sung: lines up the whole song.
$('lyr-tap').addEventListener('click', () => {
  if (source === 'ext') {
    if (!ext.running) return toast('Press Start first, then tap when the first line is sung');
    ui.send_message('lyrics_timer', { action: 'tap' });
    return toast('Timing adjusted');
  }
  if (!lyrics.length || !song.playing()) return toast('Press Play first, then tap when the first line is sung');
  const offset = Math.max(-15, Math.min(15, lyrics[0].t - song.time() - DISPLAY_LAG));
  $('lrc-offset').value = offset.toFixed(1);
  $('lrc-offset-val').textContent = offset.toFixed(1) + ' s';
  sendLyric(true);
  toast(`Timing set to ${offset.toFixed(1)} s`);
});
setInterval(() => {
  $('lyr-play').textContent = source === 'ext'
    ? (ext.running ? '⏸ Pause' : ext.started ? '▶ Resume' : '▶ Start lyrics')
    : song.playing() ? '⏸ Pause' : '▶ Play with lyrics';
}, 300);
// Restart button for "Other app" (long-press Play = start over)
$('lyr-play').addEventListener('contextmenu', (e) => {
  if (source !== 'ext') return;
  e.preventDefault();
  ui.send_message('lyrics_timer', { action: 'start', lines: lyrics, offset: Number($('lrc-offset').value) });
  toast('Started over');
});

player.addEventListener('play', () => { sendLyric(true); startTick(); startLevels(); });
player.addEventListener('pause', () => sendLyric(true));
player.addEventListener('ended', () => sendLyric(true));
player.addEventListener('seeked', () => sendLyric(true));

// ---------- LED matrix: send the song's loudness per band to the board ----------
// 13 bands (one per LED column), 0..8 each, about 15 times a second while a song file plays.
let audioCtx = null, analyser = null, bins = null, levelTimer = null;
function startLevels() {
  try {
    if (!audioCtx) {
      audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      const srcNode = audioCtx.createMediaElementSource(player);
      analyser = audioCtx.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.6;
      srcNode.connect(analyser);
      analyser.connect(audioCtx.destination);
      bins = new Uint8Array(analyser.frequencyBinCount);
    }
    if (audioCtx.state === 'suspended') audioCtx.resume();
  } catch (e) { return; }
  if (levelTimer) return;
  levelTimer = setInterval(() => {
    if (player.paused || player.ended || source !== 'file') { clearInterval(levelTimer); levelTimer = null; return; }
    analyser.getByteFrequencyData(bins);
    const n = bins.length, levels = [];
    for (let i = 0; i < 13; i++) {
      // log-spaced bands from ~60 Hz to ~11 kHz
      const lo = Math.max(1, Math.floor(1.4 * Math.pow(n / 1.4 * 0.5, i / 13)));
      const hi = Math.max(lo + 1, Math.floor(1.4 * Math.pow(n / 1.4 * 0.5, (i + 1) / 13)));
      let sum = 0;
      for (let k = lo; k < hi; k++) sum += bins[k];
      const v = sum / (hi - lo) / 255;
      levels.push(Math.max(0, Math.min(8, Math.round((v - 0.25) / 0.65 * 8))));
    }
    ui.send_message('audio_levels', { levels });
  }, 66);
}

// ---------- 3D shapes ----------
function renderShapes(s) {
  const sh = s.shapes || {};
  const grid = $('shape-grid');
  if (grid.querySelectorAll('button').length !== (s.shape_list || []).length) {
    grid.innerHTML = '';
    let group = null;
    for (const [key, label, g] of s.shape_list || []) {
      if (g && g !== group) {
        group = g;
        const h = document.createElement('div');
        h.className = 'shape-group';
        h.textContent = g;
        grid.appendChild(h);
      }
      const b = document.createElement('button');
      b.textContent = label;
      b.dataset.shape = key;
      b.addEventListener('click', () => ui.send_message('set_shapes', { pattern: key }));
      grid.appendChild(b);
    }
  }
  for (const b of grid.querySelectorAll('button')) b.classList.toggle('sel', !sh.cycle && b.dataset.shape === sh.pattern);
  $('sh-cycle').checked = !!sh.cycle;
  if (document.activeElement !== $('sh-cycle-s')) $('sh-cycle-s').value = sh.cycle_s || 12;
  $('sh-fps').value = sh.fps || 15;
  $('sh-fps-val').textContent = (sh.fps || 15) + ' fps';
}
$('sh-cycle').addEventListener('change', () =>
  ui.send_message('set_shapes', { cycle: $('sh-cycle').checked, cycle_s: Number($('sh-cycle-s').value) || 12 }));
$('sh-cycle-s').addEventListener('change', () =>
  ui.send_message('set_shapes', { cycle_s: Number($('sh-cycle-s').value) || 12, show: false }));
$('sh-fps').addEventListener('input', () => ($('sh-fps-val').textContent = $('sh-fps').value + ' fps'));
$('sh-fps').addEventListener('change', () => ui.send_message('set_shapes', { fps: Number($('sh-fps').value), show: false }));

// ---------- clock ----------
function sendClock() {
  ui.send_message('set_settings', {
    clock_style: $('c-style').value,
    clock_city: $('c-city').value.trim(),
    clock_seconds: $('c-seconds').checked,
    clock_24h: $('c-24h').checked,
    temp_unit: $('c-unit').value,
    clock_spin: $('c-spin').value,
    spin_fps: Number($('c-spin-fps').value),
  });
}
['c-style', 'c-seconds', 'c-24h', 'c-unit', 'c-spin', 'c-spin-fps'].forEach((id) => $(id).addEventListener('change', sendClock));
$('c-city-save').addEventListener('click', () => { sendClock(); toast('Looking up the temperature…'); });
$('c-city').addEventListener('keydown', (e) => { if (e.key === 'Enter') $('c-city-save').click(); });

$('lyr-fx').addEventListener('change', () => ui.send_message('set_settings', { lyrics_fx: $('lyr-fx').value }));

// ---------- notifications ----------
$('n-send').addEventListener('click', () =>
  ui.send_message('notify', { title: $('n-title').value, message: $('n-message').value, seconds: Number($('n-seconds').value) })
);

// ---------- settings ----------
function sendSettings() {
  ui.send_message('set_settings', {
    brightness: Number($('s-brightness').value),
    rotate_s: Math.max(2, Number($('s-rotate').value) || 8),
    flip_tb: $('s-flip_tb').checked,
    flip_lr: $('s-flip_lr').checked,
    invert: $('s-invert').checked,
    style: $('s-style').value,
    threshold: Number($('s-threshold').value),
    leds: $('s-leds').checked,
    led_brightness: Number($('s-led_brightness').value),
  });
}
['s-brightness', 's-rotate', 's-flip_tb', 's-flip_lr', 's-invert', 's-style', 's-threshold', 's-leds', 's-led_brightness'].forEach((id) =>
  $(id).addEventListener('change', sendSettings)
);
$('s-threshold').addEventListener('input', () =>
  ($('s-threshold-val').textContent = Number($('s-threshold').value) ? $('s-threshold').value : 'auto'));
