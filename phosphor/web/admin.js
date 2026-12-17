(function () {
  'use strict';
  function $(id) { return document.getElementById(id); }
  function cell(tr, text) { var td = document.createElement('td'); td.textContent = text; tr.appendChild(td); return td; }
  function say(t, err) { var m = $('msg'); m.textContent = t; m.className = err ? 'err' : ''; }
  function api(path, body) {
    var opt = body === undefined ? { credentials: 'same-origin' } :
      { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    return fetch(path, opt).then(function (r) {
      if (!r.ok) return r.text().then(function (t) { throw new Error(t || r.status); });
      return r.json();
    });
  }
  function ts(n) { return n ? new Date(n * 1000).toLocaleString() : '-'; }
  function button(label, fn, danger) {
    var b = document.createElement('button'); b.textContent = label; if (danger) b.className = 'danger';
    b.onclick = function () { fn().then(refresh).catch(function (e) { say(e.message, true); }); }; return b;
  }
  function status() {
    return api('/api/status').then(function (s) {
      var d = Math.floor(s.uptime / 86400), h = Math.floor(s.uptime % 86400 / 3600), m = Math.floor(s.uptime % 3600 / 60);
      $('uptime').textContent = 'up ' + (d ? d + 'd ' : '') + h + 'h ' + m + 'm';
      var st = $('stats'); st.textContent = '';
      var labels = { users: 'Users', locked: 'Locked', calls_today: 'Calls today', calls_total: 'Calls total', messages: 'Messages',
        mail: 'Mail', files: 'Files', pending: 'Pending files', downloads: 'Downloads', oneliners: 'One-liners' };
      Object.keys(labels).forEach(function (k) {
        var div = document.createElement('div'); div.className = 'stat';
        var b = document.createElement('b'); b.textContent = s.stats[k]; var sp = document.createElement('span'); sp.textContent = labels[k];
        div.appendChild(b); div.appendChild(sp); st.appendChild(div);
      });
      var tb = $('nodes'); tb.textContent = '';
      s.nodes.forEach(function (n) {
        var tr = document.createElement('tr');
        cell(tr, n.node); cell(tr, n.user || '(login)'); cell(tr, n.ip); cell(tr, n.via); cell(tr, n.activity || '-'); cell(tr, new Date(n.since * 1000).toLocaleTimeString());
        cell(tr, '').appendChild(button('Kick', function () { return api('/api/kick', { node: n.node }); }, true));
        tb.appendChild(tr);
      });
      if (!s.nodes.length) { var tr = document.createElement('tr'); cell(tr, 'No one is online.').colSpan = 7; tb.appendChild(tr); }
      var pl = $('plugins'); pl.textContent = s.plugins.length ? 'Loaded: ' + s.plugins.join(', ') : 'No plugins loaded.';
      Object.keys(s.plugin_errors).forEach(function (k) { pl.textContent += '  ✗ ' + k + ': ' + s.plugin_errors[k]; });
    });
  }
  function users() {
    return api('/api/users').then(function (list) {
      var tb = $('users'); tb.textContent = '';
      list.forEach(function (u) {
        var tr = document.createElement('tr');
        cell(tr, u.handle).className = u.locked ? 'locked' : ''; cell(tr, u.level); cell(tr, u.calls); cell(tr, ts(u.last_login));
        cell(tr, '').appendChild(button(u.locked ? 'Unlock' : 'Lock', function () { return api('/api/lock', { id: u.id, locked: !u.locked }); }, !u.locked));
        tb.appendChild(tr);
      });
    });
  }
  function refresh() { return Promise.all([status(), users()]).catch(function (e) { say(e.message, true); }); }
  $('bc').onsubmit = function (e) {
    e.preventDefault();
    api('/api/broadcast', { text: $('bctext').value }).then(function (r) { say('Sent to ' + r.sent + ' node(s).'); $('bctext').value = ''; })
      .catch(function (err) { say(err.message, true); });
  };
  refresh(); setInterval(status, 5000);
})();
