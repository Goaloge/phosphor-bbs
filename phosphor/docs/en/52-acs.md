# Access expressions (ACS)

| Term | Meaning |
|---|---|
| `s20` | level at least 20 |
| `g:vips` | member of group `vips` |
| `u:alice` | exactly this user |
| `c5` / `a30` / `p3` | at least 5 calls / account 30 days old / 3 approved uploads |
| `h8-18` / `w1-5` | hour / weekday (1=Mon to 7=Sun), may wrap (`h22-6`) |
| `l:de` | user's language |
| `y` | the last question in a menu command chain was answered yes (only there, see the menu workshop) |

Space or `&` = AND, `|` = OR, `!` = NOT, parentheses group; AND binds stronger. Examples: `s10 g:vips`, `g:vips | s100`, `!g:banned s10`, `(h8-18 w1-5) | s200`.
- An empty expression allows everyone. Nesting and length are limited.
- **Where:** message areas (read, write), file areas (see, download, upload), menu items and doors (`"acs"`), in addition to level and groups, also via QWK and NNTP.
- **Test tool:** sysop menu `A`. Wrong expressions are rejected with the error position.
- An invalid stored expression admits only sysops, who always bypass ACS. No code is ever executed.
