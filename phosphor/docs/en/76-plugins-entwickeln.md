# Developing plugins (API 1)

Anyone can write an extension without knowing the BBS code. What this page describes is supported.

## Quick start
```bash
python3 -m phosphor plugin new weather
```
```bash
python3 -m phosphor plugin test weather
```
`test` starts a throwaway BBS on your computer and shows the address and a test login. Restart after changes. Done? `plugin check weather` reports problems, `plugin pack weather` builds the ZIP to share.

## Layout
```
weather/
  plugin.json      description
  main.py          setup(api)
  lang/de.json     texts, every key starts with "weather."
  lang/en.json
  screens/         ANSI art
  README.md
```

```json
{
  "name": "weather",
  "title": {"de": "Wetter", "en": "Weather"},
  "version": "1.0.0",
  "api": 1,
  "author": "Your handle",
  "license": "MIT",
  "description": {"de": "Zeigt das Wetter.", "en": "Shows the weather."},
  "uses": ["internet"],
  "requires": [],
  "settings": [
    {"key": "url", "type": "text", "default": "https://example.org/weather.txt", "label": {"de": "Adresse", "en": "Address"}}
  ]
}
```

- `settings`: types `text`, `number`, `bool`, `choice` (with `choices`), `secret`. The control panel builds a form from them.
- `uses` is a self-declaration for the sysop and is not enforced. `requires` installs nothing.

Show pictures from `screens/` with `call.screen("name")`. The sysop can edit them in the ANSI editor (since 0.96.0): there they are called `<plugin>-<name>.ans`; the changed copy lives in the theme, takes precedence and survives plugin updates. Deleting it restores the original.

## Example
```python
import urllib.request


def setup(api):
    @api.action("show")
    async def show(call, arg):
        def load():
            with urllib.request.urlopen(api.settings["url"], timeout=10) as r:
                return r.read(2000).decode("utf-8", "replace")

        try:
            text = await api.run_blocking(load)
        except OSError:
            await call.say("weather.error")
        else:
            await call.write("\n" + call.clean(text) + "\n")
        await call.pause()

    api.menu_item("main", "Z", "weather.title", "weather.show")
```

## api (in setup)
| Function | Purpose |
|---|---|
| `@api.action("name")` | menu action `<plugin>.name`, receives `(call, arg)` |
| `api.menu_item(menu, key, text_key, action, level=0)` | menu item; if the key is taken the sysop sees a note |
| `@api.on("event")` | react to something |
| `@api.every(minutes=30)` | recurring task |
| `api.get / set / delete(key)` | own storage (JSON) |
| `api.settings`, `api.log`, `api.data_dir` | settings, log, folder for own files (backed up) |
| `await api.run_blocking(function, …)` | run slow work aside |

## call (one caller)
`await call.say(key, **values)`, `call.write(text)`, `call.screen(name)`, `call.ask(key, maxlen=40, secret=False)`, `call.key()`, `call.confirm(key)`, `call.choose(rows, title="")` (lightbar, returns the index or `None`), `call.pause()`. Without `await`: `call.clean(text)`, `call.add_time(minutes)`, `call.user` (`id`, `handle`, `level`, `lang`, `location`), `call.node`, `call.width`, `call.height`, `call.ansi`.

## api.bbs
| Function | Purpose |
|---|---|
| `users.get(id)`, `users.find(handle)`, `users.online()` | without password, e-mail, birth date |
| `areas.list(user)`, `areas.post(area, user, subject, text)` | with that user's rights; network boards only if the sysop allows it |
| `mail.send(from, to, subject, text)`, `oneliners.add(user, text)` | private message, one-liner |
| `files.areas(user)`, `files.list(area, user)` | file lists, read only |

## Events
| Event | Arguments |
|---|---|
| `startup`, `shutdown` | none |
| `login`, `logout` | `call` |
| `user_registered` | `call`, `user` |
| `message_posted` | `call` (or `None`), `area`, `message_id`, `subject` |
| `mail_sent` | `call`, `to_user`, `subject` |
| `file_uploaded` | `call`, `file_id`, `name`, `status` |
| `download` | `call`, `file_id`, `name` |
| `oneliner_added` | `call`, `text` |
| `message_received` | `area`, `message_id`, `subject` |
| `netmail_received` | `to_user`, `subject` |
| `file_received` | `area`, `name`, `file_id` |

## Good habits
- Never block; events and recurring tasks are cancelled after 30 seconds.
- Always provide both languages.
- Never put caller input unchecked into file names, commands or SQL; print foreign text with `call.clean`.

## Compatibility
`"api": 1` stays valid as long as things are only added. `api.server` and `api.db` still exist but are **internal, without guarantee**. Old single-file plugins still receive the session instead of `call`.

**A plugin can do everything the BBS can.** The interface is not a sandbox. If you need separation, use a [door](70-doors.md).

## Third-party extensions
The list is in `PLUGINS.md` in the [GitHub repository](https://github.com/Goaloge/phosphor-bbs). Add yours with a pull request.
