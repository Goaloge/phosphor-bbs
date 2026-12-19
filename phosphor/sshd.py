"""SSH-Zugang (optional, braucht das Paket `asyncssh`).

Anmeldung mit dem BBS-Benutzernamen und -Passwort. Der Benutzername `new` (oder `neu`) führt ohne
Passwort zur Registrierung. Nur Terminal-Sitzungen: keine Befehle, kein Port-Forwarding, keine SFTP-Subsysteme.
"""
from __future__ import annotations

import asyncio
import logging
import os
from typing import Callable, Optional

from . import auth

log = logging.getLogger("phosphor.ssh")


class _Reader:
    """Stellt den SSH-Eingabestrom wie einen asyncio.StreamReader bereit (und meldet Größenänderungen)."""

    def __init__(self, asyncssh, process):
        self._ssh, self._p = asyncssh, process
        self._on_size: Optional[Callable[[int, int], None]] = None

    def attach(self, callback: Callable[[int, int], None]) -> None:
        self._on_size = callback

    async def read(self, n: int) -> bytes:
        while True:
            try:
                return await self._p.stdin.read(n)
            except self._ssh.TerminalSizeChanged as exc:
                if self._on_size:
                    self._on_size(exc.width, exc.height)
            except (self._ssh.BreakReceived, self._ssh.SignalReceived):
                continue
            except (self._ssh.Error, OSError):
                return b""


class _Writer:
    def __init__(self, asyncssh, process):
        self._ssh, self._p = asyncssh, process

    def write(self, data: bytes) -> None:
        self._p.stdout.write(data)

    async def drain(self) -> None:
        try:
            await self._p.stdout.drain()
        except self._ssh.Error as exc:
            raise ConnectionResetError(str(exc))

    def close(self) -> None:
        try:
            self._p.exit(0)
        except Exception:
            pass

    def get_extra_info(self, name: str, default=None):
        return self._p.get_extra_info(name, default)


async def start_ssh(bbs):
    """Startet den SSH-Listener. Gibt None zurück, wenn asyncssh fehlt."""
    try:
        import asyncssh
    except ImportError:
        log.error("ssh_port ist gesetzt, aber das Paket asyncssh fehlt:  pip install asyncssh")
        return None

    cfg = bbs.config
    # Mehrere Hostschlüssel: Ed25519 für moderne Clients, RSA und ECDSA für ältere Terminalprogramme
    # (SyncTERM, ältere PuTTY/cryptlib-Clients können nicht alle Arten).
    key_paths = []
    for name, alg, kw in (("ssh_host_key", "ssh-ed25519", {}), ("ssh_host_key_rsa", "ssh-rsa", {"key_size": 3072}),
                          ("ssh_host_key_ecdsa", "ecdsa-sha2-nistp256", {})):
        p = bbs.base_dir / "config" / name
        if not p.exists():
            try:
                p.parent.mkdir(parents=True, exist_ok=True)
                asyncssh.generate_private_key(alg, **kw).write_private_key(str(p))
                os.chmod(p, 0o600)
                log.info("SSH-Hostschlüssel erzeugt: %s", p)
            except Exception:
                log.exception("SSH-Hostschlüssel %s konnte nicht erzeugt werden", name)
                continue
        key_paths.append(str(p))
    # Auch ältere Verfahren zulassen, aber hinter den modernen: CBC-Chiffren für alte Clients.
    from asyncssh import encryption as _enc
    ciphers = [a.decode() for a in _enc.get_default_encryption_algs()]
    for extra in (b"aes256-cbc", b"aes192-cbc", b"aes128-cbc"):
        if extra in _enc.get_encryption_algs() and extra.decode() not in ciphers:
            ciphers.append(extra.decode())

    class BBSSSHServer(asyncssh.SSHServer):
        def __init__(self):
            self.conn = None
            self.ip = "?"

        def connection_made(self, conn):
            self.conn = conn
            peer = conn.get_extra_info("peername")
            self.ip = peer[0] if peer else "?"
            if bbs.guard.banned_now(self.ip):
                conn.abort()

        def begin_auth(self, username: str) -> bool:
            return username.lower() not in ("new", "neu")      # "new": Registrierung ohne Passwort

        def password_auth_supported(self) -> bool:
            return True

        async def validate_password(self, username: str, password: str) -> bool:
            if bbs.guard.banned_now(self.ip):
                self.conn.abort()
                return False
            user = bbs.db.get_user_by_handle(username)
            loop = asyncio.get_running_loop()
            ok = await loop.run_in_executor(
                None, auth.verify_password, password, user["pw_hash"] if user else auth.DUMMY_HASH)
            if user and ok and not user["locked"]:
                self.conn.set_extra_info(bbs_user_id=user["id"])
                return True
            log.warning("SSH-Fehlversuch von %s (Benutzer %r)", self.ip, username[:20])
            bbs.guard.fail(self.ip)
            return False

    async def handle(process) -> None:
        writer = _Writer(asyncssh, process)
        if process.command is not None or process.subsystem:
            process.stdout.write(b"This service only offers an interactive terminal.\r\n")
            process.exit(1)
            return
        if process.get_terminal_type() is None:
            process.stdout.write(b"A terminal is required. Use:  ssh -t ...\r\n")
            process.exit(1)
            return
        width, height, _, _ = process.get_terminal_size()
        uid = process.get_extra_info("bbs_user_id")
        try:
            await bbs.serve(_Reader(asyncssh, process), writer, via="ssh", secure=True, telnet=False,
                            preauth_id=uid, register_first=uid is None, size=(width, height))
        finally:
            writer.close()

    options = dict(server_factory=BBSSSHServer, server_host_keys=key_paths, encryption_algs=ciphers,
                   process_factory=handle, encoding=None, line_editor=False, login_timeout=60, allow_scp=False)
    if os.name == "posix":
        # asyncssh schaltet das von sich aus ab; dann bleibt der Port nach einem Neustart bis zu einer Minute gesperrt
        options["reuse_address"] = True
    listener = await asyncssh.listen(cfg.host, cfg.ssh_port, **options)
    log.info("SSH aktiv auf Port %d", listener.get_port())
    return listener
