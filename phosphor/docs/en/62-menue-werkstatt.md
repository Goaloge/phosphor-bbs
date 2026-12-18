# Menu workshop: build your own menu

Goal: a submenu "Playground" in the main menu with doors, top lists and an info page.

## How menus work
A menu is a list of items. Each has a **key**, a **text** and an **action**. `goto:name` opens another menu, `back` returns. All actions are in the menu command reference.

## In the panel
1. Menüs → new menu with id `play`, titles "Spielwiese" and "Playground".
2. Add items:

| Key | Text | Action |
|---|---|---|
| `G` | Doors | `doors` |
| `T` | Top lists | `toplists` |
| `I` | Info | `show:play` |
| `Q` | Back | `back` |

3. Save. Then add an item to menu `main` with a free key, e.g. `X`, and action `goto:play`.

## As a file
The same in `instance/themes/default/menus.json`. Texts for hand-written menus belong in `lang/de.json` and `lang/en.json`:

```json
{"play": {"title": "menu.play.title", "items": [
  {"key": "G", "text": "menu.play.doors", "action": "doors"},
  {"key": "Q", "text": "menu.play.back", "action": "back"}
]}}
```

## Check
```bash
python3 -m phosphor menucheck --dir instance
```

## Refine
- **For some only:** `level` or `acs` on the item.
- **Greeting on entry:** `on_enter` with `show:play,nopause`.
- **Several steps:** `show:rules,nopause;doors`.
- **Own picture:** draw it in the ANSI editor, set it as `screen` and give the items `x` and `y`.

## More options

- **Copy as new menu:** in an open menu the button creates a copy under a new id, with all items and texts. Handy to use a built-in menu as a template without changing it.
- **Colour of the selection bar** per menu (`"bar"`), and "Bar" per item (`"hl"`). The order of levels is described in the manual under "Themes".
- The menu check (`menucheck`) knows `bar` and reports an invalid value.
