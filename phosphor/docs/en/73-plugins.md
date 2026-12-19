# Plugins

A plugin is a Python file in the instance's `plugins/` with `setup(api)`, enabled in `config/bbs.json`:

```json
"plugins_enabled": ["hello", "quote"],
"plugins": {"quote": {"extra": ["My own saying"]}}
```

`hello` and `quote` are included. Your own:

```python
def setup(api):
    api.strings("en", {"my.title": "My plugin"})
    @api.action("hi")                       # becomes "<filename>.hi"
    async def hi(s, arg):
        await s.term.send("Hello |UN!\n")
        await s.pause()
    api.menu_item("main", "X", "my.title", "myplugin.hi")
    @api.on("login")
    def on_login(session):
        api.set("last", session.user["handle"])   # own storage (JSON)
```

Events: `startup`, `shutdown`, `login`, `logout`, `user_registered`, `message_posted`, `mail_sent`, `file_uploaded`, `oneliner_added`. Plugin errors end neither the call nor other plugins; they are logged. Sysop menu `X` shows what is loaded. **Plugins run with all rights of the BBS.** Full description at the top of `phosphor/plugins.py`.


## Managing in the control panel (since 0.71.0)
Under **Erweiterungen → Plugins** (extensions) you switch plugins on and off, configure them, install them from a ZIP file and remove them. Newly installed ones are off. Changes apply after a restart. To write your own: [Developing plugins](76-plugins-entwickeln.md).
