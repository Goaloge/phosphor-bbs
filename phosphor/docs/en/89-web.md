# Web terminal and dashboard

`"web_port": 8080` (off by default), bound to `web_host` (`127.0.0.1`).

- `http://localhost:8080/`: terminal in the browser with its own ANSI emulator, no external libraries.
- `http://localhost:8080/admin`: sysop dashboard (statistics, kick, broadcast, plugins, lock users), audit-logged.
- For outside access put a **reverse proxy with TLS** in front (WebSocket path `/ws`) or use `web_tls`. The dashboard refuses unencrypted remote logins. Behind a proxy all visitors share its address, so per-IP limits apply jointly.

## Homepage

The web server can show a homepage at `/`; the terminal then lives at `/terminal`. Set it up in the control panel under **Appearance → Homepage**: switch it on, choose web port and reachability, enter your texts, **save**. Port and address apply after a restart, content and look at once.
 With **Show the terminal inside the page** the button opens the terminal right on the home page instead of a page of its own. It connects only on the click, so mere visitors take no node. The frame around it is made of the theme screens `term_top` and `term_bottom` (editable in the ANSI editor).
**Content:** heading, tagline, welcome text, news, dial-in address and optionally the browser-terminal button, Telnet/SSH, new files, numbers and oneliners (with names, off by default). Only file areas a guest may see are listed. Files cannot be downloaded from the homepage.

**Themes:** every theme can have a web design in `themes/<name>/web/`: `web.json` (colours `bg`, `panel`, `text`, `accent`, `link`), `style.css` and `logo.png`. The homepage page writes these into your instance. The header picture is one of the theme's screen files, such as `banner.ans`.

Make it reachable from outside only with TLS (see above), otherwise logins in the browser terminal cross the network unencrypted.

## Putting the homepage on the internet

At home `web_host` = `0.0.0.0` is enough. For the internet the connection should be encrypted (HTTPS), otherwise passwords typed into the browser terminal can be read. A **reverse proxy** in front obtains the certificate and forwards to the BBS. You need a DDNS name, here `bbs.example.org`.

### Option A: no NAS, Caddy on the BBS machine

Set `web_host` to `127.0.0.1` and install Caddy:

```bash
sudo apt install caddy
```

Replace `/etc/caddy/Caddyfile` with:

```
bbs.example.org {
    reverse_proxy 127.0.0.1:8080
}
```

```bash
sudo systemctl restart caddy
```

Forward ports **80 and 443** (TCP) in the router to the BBS machine. Caddy obtains and renews the certificate. All visitors appear under this machine's address and count as encrypted, so the `/admin` dashboard is reachable from outside too: set `web_admin` to `false` if you do not need it.

### Option B: a Synology NAS is already there (uses port 80)

1. Create a second name, e.g. under **Control Panel → External Access → DDNS** (`name.synology.me`).
2. **Control Panel → Security → Certificate → Add:** a Let's Encrypt certificate for that name.
3. **Control Panel → Login Portal → Advanced → Reverse Proxy → Create:** source HTTPS, your name, port 443. Destination HTTP, IP of the BBS machine, port 8080.
4. There choose **Custom Header → Create → WebSocket**, otherwise the browser terminal stays empty.
5. Assign the certificate to the new entry under **Certificate → Settings**.
6. Forward port **443** in the router to the NAS.

`web_host` stays `0.0.0.0`. The dashboard refuses logins this way; use the control panel at home.

### Option C: your own certificate, no proxy

Point `tls_cert` and `tls_key` at your files and set `web_tls` to `true`. With the self-made certificate (`python3 -m phosphor cert`) browsers warn every visitor.

Telnet (plain-text passwords) and SSH are not affected by any of this.
