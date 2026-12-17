# Writing messages: the editor

With ANSI and at least 40 × 12 characters, messages and mail open a word-wrapping editor. Arrows, Home, End and page keys move the cursor. **ESC** shows the commands (S save, A abort, Q quote, D delete line, K cut, E paste, U reflow); Ctrl-Z, Ctrl-A, Ctrl-Q, Ctrl-Y and `/s`, `/a` on their own line work directly. When replying, Ctrl-Q opens the quote window: Enter takes the marked line, `A` all, ESC closes. Some clients swallow Ctrl keys; use ESC then. Without ANSI or with `fse_enabled` off you get the line editor.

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
