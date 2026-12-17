# Troubleshooting

## The BBS does not start
- Is another one already on the port? Change `port` or stop the other.
- Does it report a broken file (`bbs.json`, `ftn.json`)? The panel shows the log; the previous version is next to it as `.bak`.

## Nobody can connect from outside
`host` must be the right interface and the port open in router and firewall. Test with `localhost` first.

## Umlauts or frames look wrong
Wrong character set. Turn off `detect_terminal` and choose by hand: SyncTERM and NetRunner usually CP437, modern terminals UTF-8.

## Login waits a second
The terminal does not answer the detection query. Harmless.

## A new menu item is missing
You have your own `menus.json` in the instance theme. Add the action (see the menu reference) and check with `python3 -m phosphor menucheck`.

## Zmodem does not work
`sz` and `rz` (lrzsz) must be installed. Otherwise use Ymodem.

## A door does not start
Look at the log. DOS doors: check the DOSBox-X path, start command and FOSSIL driver, enable "show window".

## I locked myself out
`python3 -m phosphor passwd <sysop>`. For an IP ban add the address to `config/ip_whitelist.txt`.

## Changed settings have no effect
`bbs.json` is read at startup: restart the BBS. Texts, menus and art are reloaded automatically.

## Optional packages
| Sign | Read on |
|---|---|
| ZModem or SSH missing | page "Optional packages: SSH and ZModem" |
