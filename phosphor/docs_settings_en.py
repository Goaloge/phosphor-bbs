"""Englische Namen und Erklärungen der Einstellungen. Ein Test verlangt, dass jedes Feld der Oberfläche hier steht."""

GROUP_TITLES = {"Grundlagen": "Basics", "Sprache": "Language", "Benutzer & Anmeldung": "Users and login",
                "Limits & Ratios": "Limits and ratios", "Dateien": "Files", "Sicherung & Wartung": "Backup and maintenance",
                "Zugänge": "Access services", "E-Mail": "E-mail", "Sonstiges": "Miscellaneous"}

_TEXT = """
bbs_name|BBS name|Shown on the welcome screen and in messages.
bbs_location|BBS location|For example "Berlin". Themes can show it with |BL.
sysop_name|Sysop name|Handle of the administrator. An existing account is not renamed by this.
host|Listen address|0.0.0.0 = reachable from anywhere, 127.0.0.1 = this computer only.
port|Telnet port|Default 2323. Ports below 1024 need admin rights on Linux/macOS.
max_nodes|Simultaneous callers|Maximum number of nodes.
max_per_ip|Connections per address|Limits multiple calls from the same IP.
theme|Theme|Folder name under themes/ (default: default).
themes|Selectable themes|Comma separated. Callers switch in their profile; the theme above is always included.
ask_theme|Ask for a theme on connect|
update_check|Point out new versions|The control panel asks GitHub at most every 12 hours for the latest version (anonymous, no data of the BBS). Nothing is downloaded or installed.
bar_color|Colour of the selection bar|Name (blue, cyan, green, red, magenta, brown, gray, black) or code like |17|15. Empty = theme default.
msg_new_mark|Sign for unread messages|One character, e.g. * or >. A colour code in front sets the colour (pipe 12 = light red, pipe 10 = green). Empty = green star.
detect_terminal|Detect the terminal|Only asks for the character set if the terminal does not answer.
page_hours|Sysop paging hours|HH:MM-HH:MM, e.g. 18:00-23:00. Empty = always.
filenews_days|Announce new files every (days)|0 = off. A message is only posted when there are new files.
filenews_boards|Boards for the file announcement|The ticked boards. Net boards send it to the network.
filenews_areas|Only announce these file areas|Nothing ticked = all a new user may see.
filenews_lang|Language of the file announcement|German or English.
ad_days|Post the advertisement every (days)|0 = off. Many networks allow ads only in certain boards.
ad_boards|Boards for the advertisement|The ticked boards. Net boards send it to the network.
ad_art|Picture for the advertisement|An ANSI picture from gallery/ or the bundled one. A line [ANSI] in the text sets its place.
ad_art_boards|Boards for the advertisement with picture|Only these get the picture. Many network boards do not want colour codes.
ad_subject|Subject of the advertisement|Empty = name of the BBS.
ad_text|Advertisement text|{bbs} and {sysop} are replaced by the name of the BBS and of the sysop.
holiday_screens|Show holiday screens|On holidays callers see a theme screen (holiday_<name>) on their first call of the day.
holiday_days|Own holidays|Comma separated, e.g. 23.05 = birthday, 24.12-26.12 = festive. The screen is then holiday_birthday.
page_bell|Bell when the sysop is paged|Adds a beep in the sysop's terminal to the banner.
page_wait_minutes|How long a caller waits for the sysop (minutes)|After this the caller gives up the page.
default_lang|Default language|Preselected in the language question.
languages|Offered languages|At least one.
allow_new_users|Allow new users|If off, nobody can register.
new_user_level|Level of new users|0 to 255. Sysop rights from 200.
start_menu|Start menu|Menu shown after login (name from menus.json, default "main"). Can be overridden per user.
min_password|Minimum password length|
pw_require_upper|Password: upper and lower case|Applies to registration and password changes.
pw_require_digit|Password: at least one digit|
pw_require_symbol|Password: at least one symbol|
pw_max_age_days|Password expires after (days)|0 = never. A new one is then required at login. Passwords reset by the sysop count as expired.
system_password|System password|Required before every login (not over SSH). Empty = none. Stored in plain text in bbs.json.
reg_question1|Own registration question 1|Empty = off. A leading * makes an answer required. Answers are stored with the user and sent to the sysop.
reg_question2|Own registration question 2|Empty = off. A leading * makes an answer required. Answers are stored with the user and sent to the sysop.
reg_question3|Own registration question 3|Empty = off. A leading * makes an answer required. Answers are stored with the user and sent to the sysop.
newuser_password|New-user password|Required for registration only. Empty = none. Stored in plain text in bbs.json.
matrix_login|Menu before login|Log in, new user or quit instead of asking for the name right away.
new_user_groups|Groups of new users|Group names, comma separated. Empty = none. A group can grant access to protected areas.
promote_enabled|Promotion through use|Callers who meet the requirements of a higher level (tab "Stufen") get it at their next call, with a message.
promote_max|Highest reachable level|Nobody rises above this by themselves. Sysop levels (200 and up) are never reachable.
points_enabled|Award points|Callers collect points; a level can require a number of points.
points_call|Points per day with a call|Once a day. 0 = none.
points_time|Points per 10 minutes online|Credited at logoff.
points_read|Points per message read|Only new messages in the areas.
points_download|Points per download|Per file.
points_post|Points per message|
points_upload|Points per upload|Uploads waiting for approval do not count.
points_oneliner|Points per oneliner|
points_vote|Points per poll vote|
points_door|Points for the first game of the day|
points_daily_max|Most points per day|Protects against farming. 0 = no limit.
reg_fields|Registration questions|Details (real_name, email, location, address, zipcode, phone, mobile, birthdate, gender, user_note) and settings (theme, screen, protocol, hotkeys, editor, msg_index, date_format, tagline). The control panel shows them as a table of check boxes.
reg_required|Required questions|Same names. Required fields must be answered during registration.
mouse|Mouse in menus|Menu entries can be clicked if the terminal reports the mouse. Hold Shift to select text.
dnsbl|DNS blocklists|Zones separated by commas. Listed IPv4 addresses are rejected for Telnet, TLS and SSH. Empty = off.
ftp_anonymous|Anonymous FTP|Log in as anonymous: download only, only file areas with download level 0.
password_reset|Reset password by e-mail|Entering “?” at the password prompt mails a code to the confirmed address and lets the caller set a new password. Needs e-mail verification.
email_verify|E-mail confirmation|New users receive a code by mail and only get the full level after entering it. Needs relay_host and relay_from.
verify_level|Level until confirmed|Applies until the code is entered; never higher than the new-user level.
verify_minutes|Code valid (minutes)|
verify_daily|New codes per account and day|
min_age|Minimum age|0 = none. Otherwise the birth date is required.
notify_sysop_new_user|Notify sysops of registrations|They receive mail with name, e-mail, place and origin.
ntfy_url|ntfy address for push|e.g. https://ntfy.sh/a-long-random-name. Subscribe to the same topic in the ntfy app. Empty = off.
push_login|Push on login|Your own (sysop) logins are not reported.
push_new_user|Push on new registration|
push_page|Push on sysop page|
welcome_mail|Welcome mail to new users|
report_email|E-mail address for reports|The BBS sends you mail there. Needs relay_host and relay_from (outgoing mail).
notify_email_new_user|E-mail on new registrations|With handle, place and connection; without e-mail address, real name and IP.
report_days|E-mail statistics every (days)|7 = weekly, 0 = off. The first mail is sent right after switching on.
max_logins_per_user|Simultaneous logins per account|0 = unlimited, 1 = only one. Sysops are exempt.
login_attempts|Login attempts per call|
idle_timeout|Idle time before hang-up (seconds)|
ban_after_fails|Failures before IP ban|Within 10 minutes.
ban_minutes|IP ban duration (minutes)|
log_level|Log level|warning (important only), info (default) or debug (very detailed). Applies after a restart.
log_max_kb|Log: size per file (KB)|The next file starts at this size. Default 1000.
log_keep|Log: old files to keep|Default 5. On a Raspberry Pi with a small SD card prefer few.
binkp_timeout|BinkP: time without data (seconds)|After this a mail session is aborted. Raise it for slow links. Default 60.
binkp_session_minutes|BinkP: longest session (minutes)|Default 15.
conn_ban_count|Connections before IP ban|Bans an address that connects too often in a short time, even without a login attempt. 0 = off. Mystic default: 4.
conn_ban_window|… within (seconds)|Time window for this.
login_timeout|Time to log in (seconds)|Callers who are not logged in by then are disconnected. Registration counts, so do not set it too tight (120 to 300). 0 = off.
block_countries|Blocked countries|Country codes from which nothing is accepted, for example RU, CN. Fetch the address lists with python3 -m phosphor countries ru cn (see the handbook). Callers on a VPN appear from another country.
ban_command|Program on IP ban|Started on every new ban, without a shell; {ip} is replaced by the address. For example for the firewall (handbook, "Protection").
daily_minutes|Minutes per day|0 = unlimited. Sysops are exempt.
daily_download_mb|Download MB per day|0 = unlimited.
daily_messages|Messages per day|0 = unlimited.
timebank_max_minutes|Time bank maximum (minutes)|Users deposit unused minutes and withdraw them later. 0 = off.
bbslist_level|BBS list: level needed to suggest|From this level users may add entries. 255 = sysops only.
bbslist_dial|BBS list: allow dialling|Users may call another BBS by telnet from the list with D. Public addresses only; internal ones (192.168.x.x, localhost …) are blocked. The connection comes from your BBS address.
bbslist_dial_level|BBS list: level needed to dial|From this level users may dial. 255 = sysops only.
bbslist_approval|BBS list: approve suggestions|New entries appear after a sysop approves them.
fse_enabled|Full-screen editor|Write messages and mail full screen with ANSI, with a quote window. Off: always the line editor.
signature_lines|Auto signature lines|Users may attach a signature with this many lines. 0 = off.
ratio_enabled|Enable ratios|Downloads cost credit earned by uploading.
ratio_factor|Ratio factor|2 = 2 bytes of download per byte uploaded.
ratio_start_mb|Starting credit (MB)|
file_max_mb|Largest upload (MB)|
upload_min_free_mb|Keep free (MB)|Uploads are refused if less space would remain. 0 = do not check.
upload_approval|Uploads need approval|Uploads of normal users are only visible to the sysop first.
files_dir|Central file folder|One subfolder per file area. Empty = data/files/areas. Existing files are not moved.
file_roots|Additional allowed folders|Comma separated. File areas must lie below data/files or one of these.
desc_sources|Sources for file descriptions|Order, first match wins: desc, file_id, desc_sdi, descript_ion, index, comment.
import_check_zip|Fully check ZIPs on mass upload|Test-unpacks every ZIP and skips damaged ones. Off: faster, only the table of contents is read. Uploads by users are always checked.
netbox_show|Network addresses in the message menu|Shows name@address for each network. Every caller can turn it off in the profile.
ansi_post_users|ANSI pictures for all users|Users may put a picture into their message with a line [ANSI]. Sysops always may.
desc_colors|Coloured file descriptions|Shows colours from FILE_ID.DIZ and pipe colour codes. Off: all descriptions in one colour.
desc_audio|Description from audio metadata|MP3, WAV, FLAC, OGG, M4A and tracker modules, also inside ZIP. Used when no other source provides anything.
echo_subscribed|Network boards subscribed from the start|Off: new network boards and new users start without subscribed network boards; everyone picks in the board list (key S). Existing users keep their choice.
index_files|Index files per folder|Comma separated, e.g. files.bbs, 00index.txt.
index_format|Index file format|auto, inline, pcboard, gtpower or custom.
index_desc_first|custom: description column|-1 = none on the first line, 0 = right after the name.
index_desc_char|custom: continuation character|e.g. |. Empty = indented lines.
index_wrap|Wrap long lines at|Characters.
index_update|Update existing descriptions from the list|Applies when scanning.
index_delete|Remove processed list|Moved to data/backups once all files are registered.
import_uploader|Uploader for imports|User name. Empty = the sysop.
import_no_desc|Text for missing description|Used if nothing is found. Empty = no description.
import_ignore|Ignore while scanning|Names or patterns with * and ?, comma separated.
archivers|External unpackers|One per line: extensions, list, extract and get-one commands with {archive}, {dir}, {member}, separated by a vertical bar. ZIP and TAR need no program. These commands run on this computer.
extract_max_mb|Unpack: maximum MB|
extract_max_files|Unpack: maximum files|
extract_max_ratio|Unpack: maximum size ratio|Unpacked divided by packed; guards against zip bombs.
scan_command|Virus scanner command|Optional, e.g. clamscan --no-summary {file}. If it fails the file is rejected.
sz_path|Path to sz (Zmodem send)|Empty = search PATH.
rz_path|Path to rz (Zmodem receive)|Empty = search PATH.
backup_time|Daily backup at|HH:MM, empty = off.
cleanup_time|Daily maintenance at|HH:MM, empty = off.
backup_keep|Backups to keep|
backup_files|Include file areas|Makes backups larger.
backup_target|Second backup target|Folder on a USB stick, external disk, network drive or cloud folder. Best chosen on the “Backup” page. Empty = none.
backup_mirror|Mirror file areas to the second target|Copies only new and changed files, deletes nothing there.
backup_command|Command after the backup|No shell; {file} is replaced by the archive, e.g. rclone copy {file} cloud:bbs. Empty = none.
keep_calls_days|Keep call log (days)|
files_by_name|Sort file lists by name|Otherwise in the order of arrival.
massupload_time|Daily mass upload at|Registers new files from area folders. HH:MM, empty = off.
purge_time|Daily purge at|Old messages, inactive and expired accounts. HH:MM, empty = off.
msg_max_messages|Messages per area (default)|0 = unlimited. Each area can have its own value.
msg_max_age_days|Maximum message age in days (default)|0 = unlimited. Messages not yet sent to FidoNet are kept.
purge_inactive_days|Delete accounts without a call after (days)|0 = never. Level 200+ and system accounts are never deleted.
purge_inactive_below_level|...only accounts below level|For example 100.
new_user_expire_days|New accounts expire after (days)|0 = never.
new_user_expire_to|Level after expiry|
tls_port|Telnet over TLS|0 = off. Needs a certificate (Tools).
tls_cert|TLS certificate|Path, relative to the instance or absolute.
tls_key|TLS key|
ssh_port|SSH|0 = off. Needs the Python package asyncssh.
web_port|Web terminal and dashboard|0 = off.
local_login|Local login|Allows the "local" command and button: no password, but only from this computer with a one-time ticket.
web_host|Web address|127.0.0.1 = local only. For outside access use a reverse proxy with TLS.
web_tls|Web over HTTPS|Uses tls_cert and tls_key.
web_terminal|Allow web terminal|
web_admin|Allow web dashboard|
nntp_port|NNTP for newsreaders|0 = off.
nntp_host|NNTP address|
nntp_tls|NNTP over TLS|Login only over TLS or locally.
nntp_anonymous|Read NNTP without login|Public areas.
smtp_port|SMTP reception|0 = off. Mail to handle@domain arrives in private mail.
smtp_host|SMTP address|
smtp_max_kb|Largest mail (KB)|
pop3_port|POP3 for mail programs|0 = off. Login only over TLS or locally.
pop3_host|POP3 address|
pop3_tls|POP3 over TLS|Needs the certificate.
ftp_port|FTP for files and QWK|0 = off. Login only over TLS or locally.
ftp_host|FTP address|
ftp_tls|FTP over TLS (implicit)|Needs the certificate.
ftp_pasv_min|FTP data ports from|For the firewall; 0 = any.
ftp_pasv_max|FTP data ports to|
qwk_net_accounts|QWK network: accounts of other BBSes|Their messages keep the sender as name@account.
gateway_domain|Gateway domain|For handle@domain addresses and message IDs.
relay_host|SMTP relay for sending|Empty = sending off.
relay_port|Relay port|
relay_user|Relay user|
relay_password|Relay password|Stored in plain text in bbs.json (readable by the owner only, mode 600). Best use a mailbox of its own with an app password.
relay_from|Sender address|e.g. bbs@example.org
relay_starttls|Use STARTTLS|
email_level|Level needed to send|
email_daily|Mails per user and day|
qwk_id|QWK BBS ID|Up to 8 characters A-Z/0-9, empty = derived from the name.
qwk_max_messages|QWK: messages per packet|
spy_enabled|Sysops may watch|Recorded in the audit log. Mention it in your terms of use on public systems.
spy_takeover|...and type for the caller|The caller is told.
plugins_enabled|Active plugins|Comma separated, e.g. hello, quote. Plugins run with all rights of the BBS.
"""

FIELDS = {key: (label, help_text) for key, label, help_text in (line.split("|", 2) for line in _TEXT.strip().splitlines())}
