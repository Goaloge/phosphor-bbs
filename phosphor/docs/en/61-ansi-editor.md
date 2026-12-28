# The ANSI editor

In the panel under **ANSI-Editor**: pen, half-block brush, line, rectangle, filled rectangle, fill, text, selection (⌘C/⌘X/⌘V, arrows move, Del), eyedropper, eraser; undo ⌘Z, save ⌘S. 16 foreground and 8 background colours, CP437 characters, 40 to 160 columns, up to 200 rows. Saved as pipe text to `themes/<theme>/screens/`; a file named like a built-in picture replaces it (delete to restore). "Als .ans exportieren" writes CP437 with SAUCE to `<instance>/export/`. If a menu uses the picture, items can be placed by click. No layers; blinking and 24-bit colour from foreign files are lost.

## ANSI gallery

`A` in the main menu. Put `.ans` or `.asc` pictures into the `gallery/` folder of your instance (no subfolders, 512 KB per file at most). The list shows title, artist and group from the SAUCE block, or the file name without one. Wide pictures are built at their SAUCE width (160 columns at most) and wrap in narrow windows. Up to 200 lines are shown. The folder is part of the backup.

With the lightbar on, pick a picture with the arrow keys and press Enter to show it; the bar returns to it afterwards.

## Scrolling text
A ticker moves while the BBS waits for the caller in a menu or at “press a key”.

**In the ANSI editor:** press **+ Lauftext** (ticker), enter the text, then click the picture with the ticker tool. Row, column, width, speed (1 to 20 characters per second) and colours can be set, at most 8 per picture (animations included). It is stored in the file as `{{TICKER row,col,width,speed,fg,bg:Text}}`. The `.ans` export leaves it out.

**In text (text files and texts):** `|TK[Your text]` places the ticker where the command stands. With width and speed: `|TK[30,8:Your text]`. It uses the last colour code before it. Square brackets are not possible inside. Placeholders such as `|UN` are replaced.

Without ANSI, in command-line mode and on screens without a key press the start of the text is shown standing still. The ticker stops when the screen scrolls away. The command has no effect in callers’ messages.

## Height: 24 or 25 lines

Many terminal programs use one of the 25 lines for their status bar. The border around the drawing area ends exactly at the picture edge (column 80 and the last line). The dashed line in the editor marks the end of line 24. If a menu picture is taller than the caller's terminal, the BBS leaves out lines that look like the line above (empty frame sides, for example), below the last menu item, so nothing scrolls away at the top. Without such lines the bottom is cut off. A menu picture of at most 24 lines is safest.

## Animations and blinking

**In texts:** `|AN[4:-,\,|,/]` switches between four frames four times a second at this spot, `|BL[NEW!]` makes the text blink. Frames are separated by commas (at most 16); the colour is that of the last colour code before. Square brackets cannot be used inside.

**In the ANSI editor:** press **+ Animation** or **+ Blink**, enter the frames and click on the picture with the **Ticker** tool. The file contains `{{ANIM row,col,speed,fg,bg:frame1,frame2}}`. Exporting as `.ans` drops the animation.

A preview plays in the ANSI editor above the input fields and under **Texts** in the terminal preview.

At most 8 tickers and animations together. They run with ANSI only, while the BBS waits for a key.
