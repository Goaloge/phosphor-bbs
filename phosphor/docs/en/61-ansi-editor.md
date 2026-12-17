# The ANSI editor

In the panel under **ANSI-Editor**: pen, half-block brush, line, rectangle, filled rectangle, fill, text, selection (⌘C/⌘X/⌘V, arrows move, Del), eyedropper, eraser; undo ⌘Z, save ⌘S. 16 foreground and 8 background colours, CP437 characters, 40 to 160 columns, up to 200 rows. Saved as pipe text to `themes/<theme>/screens/`; a file named like a built-in picture replaces it (delete to restore). "Als .ans exportieren" writes CP437 with SAUCE to `<instance>/export/`. If a menu uses the picture, items can be placed by click. No layers; blinking and 24-bit colour from foreign files are lost.

## ANSI gallery

`A` in the main menu. Put `.ans` or `.asc` pictures into the `gallery/` folder of your instance (no subfolders, 512 KB per file at most). The list shows title, artist and group from the SAUCE block, or the file name without one. Wide pictures are built at their SAUCE width (160 columns at most) and wrap in narrow windows. Up to 200 lines are shown. The folder is part of the backup.
