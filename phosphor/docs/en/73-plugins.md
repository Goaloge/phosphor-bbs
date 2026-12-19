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


## Moving a plugin to another menu or key (since 0.71.3)
Many plugins add themselves to the main menu (the weather plugin on **U**, for example). That automatic item only exists in the running BBS, so the menu editor does not show it and cannot move it. Add an item of your own instead:

1. Switch the plugin on under **Erweiterungen → Plugins** (extensions) and restart the BBS. Only then does it report the plugin's actions.
2. Under **Menüs** (menus) open the menu you want, add an item and choose key and text.
3. For the action click **Aktion wählen …** (choose action) and pick it from the group **Plugins**, for example `wetter.show`.
4. Save. The running BBS applies it without a restart.

As soon as the action is in any menu, the automatic item is left out, so it does not appear twice. Remove your item and the automatic one returns. To make the plugin unreachable altogether, switch it off.

If a plugin is switched off, your items stay in the menus; callers are then told that the action does not exist, and `phosphor menucheck` points it out.

## Managing in the control panel (since 0.71.0)
Under **Erweiterungen → Plugins** (extensions) you switch plugins on and off, configure them, install them from a ZIP file and remove them. Newly installed ones are off. Changes apply after a restart. To write your own: [Developing plugins](76-plugins-entwickeln.md).
