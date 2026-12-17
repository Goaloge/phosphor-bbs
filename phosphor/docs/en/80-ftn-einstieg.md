# FidoNet: your first connection

## The terms
- **Network:** a group of boards exchanging messages.
- **Uplink:** the board you get your mail from.
- **Echo:** a public board in the network.
- **Netmail:** private network mail.
- **Address:** `zone:net/node`, e.g. `2:240/9999`.

## Preparation
1. Ask the network coordinator for a node number.
2. Your uplink gives you: address, host name and port, session password, packet password, AreaFix password.

## Enter it
1. Panel → FidoNet → Server: your address, origin text.
2. Add the link: address, host, passwords, netmail on.
3. Polling interval, e.g. 60 minutes.

## Order boards
1. FidoNet → Echomail: "Liste anfordern" puts a netmail to AreaFix into the outbound.
2. After the next call the answer is in your mail.
3. Start with **one test echo** and map each echo to a local area.

## First call
Sysop menu `W`: poll and check for errors; `bbs.log` has details. Then write a test message in the test echo.

## If nothing arrives
| Symptom | Cause |
|---|---|
| no connection | host, port, firewall |
| password rejected | session password |
| packets in `data/ftn/bad` | packet password or unknown echo |

## Also possible
- **Encrypted connection** (BinkP over TLS): page on several networks.
- **Distributing your own files** (auto-hatch): page on TIC and FREQ.
- **Allowing echoes by group:** page on hub operation.
- **Urgent or held netmail:** netmail flags on the FidoNet page.

## Important
FidoNet functions are tested only between Phosphor instances, not against binkd, Mystic or Synchronet. Tell your uplink and start carefully.
