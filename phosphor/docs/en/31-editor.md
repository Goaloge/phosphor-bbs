# Writing messages: the editor

With ANSI and at least 40 × 12 characters, messages and mail open a word-wrapping editor. Arrows, Home, End and page keys move the cursor. **ESC** shows the commands (S save, A abort, Q quote, D delete line, K cut, E paste, U reflow); Ctrl-Z, Ctrl-A, Ctrl-Q, Ctrl-Y and `/s`, `/a` on their own line work directly. When replying, the original is already in the text as a quote, as in email: a line "On 2026-12-19 14:05, Name wrote:", below it the original with `> ` in front (at most 40 lines, without signature, tearline, origin line and tagline) and a blank line to continue on. Delete what you do not need with Ctrl-K. The line editor asks "Quote the original?" and inserts the same quote. Some clients swallow Ctrl keys; use ESC then. Without ANSI or with `fse_enabled` off you get the line editor.

## Header and command window as templates (since 0.57.0)

Two pictures decide how the editor looks, and both can be changed in the panel's ANSI editor (names `edit_head` and `edit_menu`):

- **Header above the text** (`edit_head`): up to eight lines. `|SU` is replaced by the subject, `|WH` by the board or the recipient. The text starts below the picture. Without the picture you get the old subject line and a rule.
- **Command window on ESC** (`edit_menu` with the `edit` menu): ESC opens a window over the text instead of the command line. Arrows and Enter choose, so does the key at an item, ESC closes it. The items sit in the `edit` menu (menu workshop) at their place in the picture and call the action `editcmd:<command>`: `save`, `park`, `abort`, `spell`, `delline`, `cut`, `paste`, `reflow` (empty = back to the text). Texts, colours and keys change there like in any menu. If the window is too big for the terminal or there is no picture, the command line at the bottom comes back.

The "gehirn" theme ships both pictures in its own style.

## Paragraphs, lines, words

| Key | Effect |
|---|---|
| Ctrl-B | Reflow the paragraph. Blank lines and quote lines (`>`) bound it |
| Ctrl-K | Cut a line; pressed repeatedly in a row, the lines are collected |
| Ctrl-U | Paste the cut lines before the cursor line (as often as you like) |
| Ctrl-T / Ctrl-R | one word left / right |
| Ctrl-W | Delete the word left of the cursor |

Web browsers and some terminals keep Ctrl-W, Ctrl-T or Ctrl-R for themselves. Reflow, cut and paste also work through ESC (U, K, E). The line editor has none of these.

## Drafts

If the connection drops while you are writing (hang-up, timeout, disconnect), the BBS keeps the text.

- The next time you write it asks whether to load your interrupted draft. With `Y` the text is back in the editor, under the subject you just entered.
- With `N` the draft stays and is offered again.
- Once loaded it is done as soon as you save or deliberately abort.
- Up to **five** drafts per user; the oldest is dropped. With several you pick from a list. A new interruption replaces the draft you loaded.
- Keep one on purpose: ESC, then `M`; `/e` in the line editor. Text from private or mass mail is only offered when writing mail, never for a public board. A draft from a board can be loaded anywhere.
- In the line editor the line not yet finished with Enter is lost.
- A deliberate abort (`/a`, ESC) saves nothing.

## Spell check

`ESC` `P` or `Ctrl-P` jumps to the next unknown word, see the comfort page (Spell check).

## ANSI pictures in your own messages (since 1.0.39)

In a board, write a line that holds only `[ANSI]`. After saving you choose the picture, view it and then the finished message; the picture takes the place of that line. You can pick from the gallery (folder `gallery`, put your own `.ans` files there) and from theme pictures without placeholders. A still picture of at most 79 columns and 100 rows is sent, without animations. Sysops always may, other users with the setting “ANSI pictures for all users” (`ansi_post_users`). The terminal needs ANSI. Not every network area allows pictures.
