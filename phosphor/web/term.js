// Kleiner ANSI-Terminal-Emulator für das Phosphor-BBS (keine Abhängigkeiten).
// Unterstützt, was das BBS und einfache Doors senden: SGR-Farben, Cursor, Löschen, Bildschirm scrollen.
(function () {
  'use strict';
  var COLS = 80, rows = 25;
  var screen = document.getElementById('screen'), status = document.getElementById('status');
  var kbd = document.getElementById('kbd');
  var DEF = 7;                          // Standard-Vordergrund
  var cx = 0, cy = 0, pendingWrap = false, saved = [0, 0];
  var fgBase = 7, bgc = 0, bold = false, reverse = false;
  var grid = [];                        // Zeilen aus {c: Zeichen, a: Attribut}
  var dirty = false;

  function blank() { return { c: ' ', a: DEF }; }       // Attribut = fg | bg << 5
  function blankRow() { var r = []; for (var i = 0; i < COLS; i++) r.push(blank()); return r; }
  function reset() { grid = []; for (var i = 0; i < rows; i++) grid.push(blankRow()); cx = cy = 0; pendingWrap = false; }
  function resizeGrid(n) {
    while (grid.length < n) grid.push(blankRow());
    while (grid.length > n) { grid.shift(); cy = Math.max(0, cy - 1); }
    rows = n; cy = Math.min(cy, rows - 1);
  }
  function scroll() { grid.shift(); grid.push(blankRow()); }
  function lf() { if (cy >= rows - 1) scroll(); else cy++; }
  function curAttr() {
    var f = fgBase + (bold ? 8 : 0), b = bgc;
    if (reverse) { var t = f & 7; f = b; b = t; }
    return f | (b << 5);
  }
  function put(ch) {
    if (pendingWrap) { cx = 0; lf(); pendingWrap = false; }
    grid[cy][cx] = { c: ch, a: curAttr() };
    if (cx >= COLS - 1) pendingWrap = true; else cx++;
  }
  function clearRange(y, x0, x1) { for (var x = x0; x <= x1; x++) grid[y][x] = { c: ' ', a: DEF }; }

  function sgr(p) {
    if (!p.length) p = [0];
    for (var i = 0; i < p.length; i++) {
      var n = p[i];
      if (n === 0) { fgBase = 7; bgc = 0; bold = false; reverse = false; }
      else if (n === 1) bold = true;
      else if (n === 22) bold = false;
      else if (n === 7) reverse = true;
      else if (n === 27) reverse = false;
      else if (n >= 30 && n <= 37) fgBase = n - 30;
      else if (n === 39) fgBase = 7;
      else if (n >= 40 && n <= 47) bgc = n - 40;
      else if (n === 49) bgc = 0;
      else if (n >= 90 && n <= 97) { fgBase = n - 90; bold = true; }
      else if (n >= 100 && n <= 107) bgc = n - 100;
    }
  }
  function csi(params, final) {
    var p = params.replace(/^[?>=]/, '').split(';').map(function (s) { return s === '' ? 0 : parseInt(s, 10) || 0; });
    var a = p[0] || 1;
    pendingWrap = false;
    switch (final) {
      case 'm': sgr(params.split(';').map(function (s) { return s === '' ? 0 : parseInt(s, 10) || 0; })); break;
      case 'H': case 'f': cy = Math.min(rows, Math.max(1, p[0] || 1)) - 1; cx = Math.min(COLS, Math.max(1, p[1] || 1)) - 1; break;
      case 'A': cy = Math.max(0, cy - a); break;
      case 'B': cy = Math.min(rows - 1, cy + a); break;
      case 'C': cx = Math.min(COLS - 1, cx + a); break;
      case 'D': cx = Math.max(0, cx - a); break;
      case 'G': cx = Math.min(COLS, Math.max(1, a)) - 1; break;
      case 'd': cy = Math.min(rows, Math.max(1, a)) - 1; break;
      case 'J':
        if (p[0] === 2 || p[0] === 3) { reset(); }
        else if (p[0] === 1) { for (var y = 0; y < cy; y++) clearRange(y, 0, COLS - 1); clearRange(cy, 0, cx); }
        else { clearRange(cy, cx, COLS - 1); for (var y2 = cy + 1; y2 < rows; y2++) clearRange(y2, 0, COLS - 1); }
        break;
      case 'K':
        if (p[0] === 2) clearRange(cy, 0, COLS - 1); else if (p[0] === 1) clearRange(cy, 0, cx); else clearRange(cy, cx, COLS - 1);
        break;
      case 's': saved = [cx, cy]; break;
      case 'u': cx = saved[0]; cy = saved[1]; break;
      default: break;                   // alles andere ignorieren
    }
  }

  var mode = 0, buf = '';               // 0 Text, 1 ESC, 2 CSI, 3 OSC
  function feed(text) {
    for (var i = 0; i < text.length; i++) {
      var ch = text[i], code = ch.charCodeAt(0);
      if (mode === 0) {
        if (code === 27) mode = 1;
        else if (ch === '\r') { cx = 0; pendingWrap = false; }
        else if (ch === '\n') { pendingWrap = false; lf(); }
        else if (ch === '\b') { cx = Math.max(0, cx - 1); pendingWrap = false; }
        else if (ch === '\t') { cx = Math.min(COLS - 1, (Math.floor(cx / 8) + 1) * 8); }
        else if (code >= 32 && code !== 127) put(ch);
      } else if (mode === 1) {
        if (ch === '[') { mode = 2; buf = ''; }
        else if (ch === ']') { mode = 3; buf = ''; }
        else mode = 0;
      } else if (mode === 2) {
        if (code >= 0x40 && code <= 0x7e) { csi(buf, ch); mode = 0; }
        else if (buf.length < 32) buf += ch;
        else mode = 0;
      } else if (mode === 3) {
        if (code === 7) mode = 0;
        else if (code === 27) mode = 1;
      }
    }
    dirty = true;
  }

  function esc(c) { return c === '&' ? '&amp;' : c === '<' ? '&lt;' : c === '>' ? '&gt;' : c; }
  function render() {
    var out = [];
    for (var y = 0; y < rows; y++) {
      var line = grid[y], x = 0;
      while (x < COLS) {
        var a = line[x].a, isCur = (x === cx && y === cy), run = '';
        var x2 = x;
        while (x2 < COLS && line[x2].a === a && !(x2 === cx && y === cy && x2 !== x)) {
          run += esc(line[x2].c); x2++;
          if (isCur) break;
        }
        var cls = 'f' + (a & 31) + ' b' + (a >> 5) + (isCur ? ' cur' : '');
        out.push('<span class="' + cls + '">' + run + '</span>');
        x = x2;
      }
      out.push('\n');
    }
    screen.innerHTML = out.join('');
  }
  function frame() { if (dirty) { dirty = false; render(); } window.requestAnimationFrame(frame); }

  // --- Verbindung -------------------------------------------------------
  var ws = null, decoder = new TextDecoder('utf-8'), encoder = new TextEncoder();
  // Lokaler Login: Die Steuer-Oberfläche öffnet die Seite mit #local=<Ticket>. Es wird nur einmal verwendet und sofort aus der Adresse entfernt.
  var localTicket = '';
  (function () {
    var m = /^#local=([A-Za-z0-9_-]{20,64})$/.exec(location.hash);
    if (m) { localTicket = m[1]; history.replaceState(null, '', location.pathname + location.search); }
  })();
  function setStatus(t, ok) { status.textContent = t; status.className = ok ? 'ok' : ''; }
  function send(str) { if (ws && ws.readyState === 1 && str) ws.send(encoder.encode(str)); }
  function sendSize() { if (ws && ws.readyState === 1) ws.send(JSON.stringify({ t: 'resize', cols: COLS, rows: rows })); }
  function connect() {
    reset(); dirty = true; decoder = new TextDecoder('utf-8'); mode = 0;
    setStatus('connecting…', false);
    ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws' + (localTicket ? '?ticket=' + localTicket : ''));
    localTicket = '';
    ws.binaryType = 'arraybuffer';
    ws.onopen = function () { setStatus('', true); sendSize(); };
    ws.onmessage = function (e) { if (typeof e.data !== 'string') feed(decoder.decode(new Uint8Array(e.data), { stream: true })); };
    ws.onclose = function () { setStatus('Disconnected – press any key or click to reconnect', false); ws = null; };
    ws.onerror = function () { };
  }
  var lineH = 18;
  function layout() {
    // Schrift so wählen, dass 80 Spalten in die Fensterbreite passen (höchstens 16px)
    var probe = document.createElement('span');
    probe.style.cssText = 'position:absolute;visibility:hidden;white-space:pre;font:16px "SF Mono",Menlo,Consolas,"DejaVu Sans Mono",monospace';
    probe.textContent = new Array(COLS + 1).join('M');
    document.body.appendChild(probe);
    var w16 = probe.getBoundingClientRect().width;
    document.body.removeChild(probe);
    var size = Math.max(7, Math.min(16, 16 * (window.innerWidth - 24) / w16));
    lineH = Math.round(size * 1.125);
    screen.style.fontSize = size.toFixed(2) + 'px';
    screen.style.lineHeight = lineH + 'px';
    var h = Math.floor((window.innerHeight - 12) / lineH);
    h = Math.max(24, Math.min(50, h));
    if (h !== rows) { resizeGrid(h); dirty = true; sendSize(); }
  }

  // --- Eingabe ----------------------------------------------------------
  var KEYS = { Enter: '\r', Backspace: '\x7f', Tab: '\t', Escape: '\x1b', ArrowUp: '\x1b[A', ArrowDown: '\x1b[B',
    ArrowRight: '\x1b[C', ArrowLeft: '\x1b[D', Home: '\x1b[H', End: '\x1b[F', PageUp: '\x1b[5~', PageDown: '\x1b[6~',
    Delete: '\x1b[3~' };
  document.addEventListener('keydown', function (e) {
    if (!ws) { if (!e.metaKey && !e.ctrlKey) connect(); e.preventDefault(); return; }
    if (e.metaKey) return;
    var s = null;
    if (e.ctrlKey && !e.altKey && e.key.length === 1 && /[a-z]/i.test(e.key)) s = String.fromCharCode(e.key.toUpperCase().charCodeAt(0) - 64);
    else if (KEYS[e.key]) s = KEYS[e.key];
    else if (e.key.length === 1 && !e.ctrlKey) s = e.key;
    if (s !== null) { send(s); e.preventDefault(); }
  });
  kbd.addEventListener('input', function () { send(kbd.value.replace(/\n/g, '\r')); kbd.value = ''; });
  document.addEventListener('paste', function (e) {
    var t = (e.clipboardData || window.clipboardData).getData('text') || '';
    send(t.slice(0, 2000).replace(/\r?\n/g, '\r')); e.preventDefault();
  });
  document.addEventListener('click', function () { if (!ws) connect(); kbd.focus(); });
  window.addEventListener('resize', layout);

  reset(); layout(); connect(); kbd.focus(); window.requestAnimationFrame(frame);
})();
