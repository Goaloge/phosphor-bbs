# Reference: ftn.json

## Top level

| Field | Default | Meaning |
|---|---|---|
| `enabled` | false | enable the network (per network; missing under `networks` means the top-level value) |
| `address` | – | own address, e.g. `2:240/9999` (required) |
| `origin` | empty | text of the origin line |
| `domain` | empty | domain of the network (since 0.42.0), e.g. `fsxnet`: BinkP reports the address as `21:1/100@fsxnet`. Per network, not inherited from the main network |
| `charset` | cp437 | character set of messages |
| `binkp_port` | 0 | port for incoming calls, 0 = none |
| `binkp_host` | 0.0.0.0 | listen address for it |
| `links` | [] | the other systems, see below |
| `areas` | {} | Echo tag → `{"area": tag, "name": name, "group": group, "origin": text}`; `origin` (since 0.40.0) replaces the origin line for this echo only (at most 56 characters), `group` bundles echoes for `@GROUP` in AreaFix |
| `hub` | false | hub operation |
| `max_hops` | 20 | drop netmail with more Via lines (1–60) |
| `nodelist` | nodelist.* | file pattern of the nodelist |
| `nodelist_strict` | false | forbid netmail to unknown nodes |
| `nodelist_accept_inbound` | false | accept delivered nodelists (CRC checked) |
| `tic` | – | `enabled`, `areas` |
| `freq` | – | `enabled`, `areas`, `max_files` (10), `max_mb` (32), `daily` (50), `import_area` |
| `networks` | [] | further networks with own `name`, `address`, `links`, `areas` |

## Per link (`links`)

| Field | Default | Meaning |
|---|---|---|
| `name` | address | display name |
| `address` | – | their address (required) |
| `host` | empty | host name to call |
| `port` | 24554 | BinkP port |
| `password` | empty | session password |
| `packet_password` | empty | packet password |
| `areas` | [] | echoes this link receives |
| `poll_minutes` | 0 | polling interval, 0 = never |
| `netmail` | false | may send and receive netmail |
| `bundle` | false | send packets as ZIP bundles |
| `active` | true | `false`: paused |
| `areafix_password` | empty | empty = AreaFix off |
| `areafix_allow` | [] | echo patterns it may subscribe |
| `uplink_password` | empty | our AreaFix password there |
| `route` | [] | route netmail for these patterns through it |
| `default_route` | false | netmail without a better route |
| `use_nodelist` | false | take host and port from the nodelist |
| `tic_password` | empty | empty = no TIC |
| `tic_areas` | [] | allowed TIC areas, `*` = all |
| `filefix_password` | empty | empty = FileFix off |
| `filefix_allow` | [] | patterns it may subscribe itself |
| `freq` | false | may request files |
| `freq_password` | empty | password for it |

See the network chapter for examples. Passwords are stored in clear text; protect the file.
