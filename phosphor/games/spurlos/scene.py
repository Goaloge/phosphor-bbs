"""Hack-Szene: reine Logik mit übergebener Uhrzeit (testbar, ohne Ausgabe).

Ablauf: Sicherungen des Ziels mit Werkzeugen umgehen, Aktion ausführen, Logs löschen, trennen.
Die Rückverfolgung läuft Sprung für Sprung gegen die Uhr.
"""
import balance


class Scene:
    def __init__(self, server, kind, tools, comps, chain_len, suspicion, calm, now, factor=1.0, login=False, sec=None):
        self.server = server
        self.kind = kind                                   # steal | delete | transfer
        self.tools = dict(tools)
        self.cpu = comps["cpu"]["lv"]
        self.cpu_cond = comps["cpu"]["cond"]
        self.slots = max(1, comps["ram"]["lv"])
        self.chain_len = chain_len
        self.start = self.last = now
        self.diff = server["diff"]
        self.sec = dict(sec) if sec else balance.security_for(self.diff)
        self.state = {k: "locked" for k in self.sec}       # locked | running | open
        self.running = {}                                  # Schlüssel -> Endzeit ("act" und "logs" eingeschlossen)
        self.per_hop = (balance.trace_seconds_per_hop(self.diff, suspicion, calm) * factor
                        * balance.whisper_factor(self.tools.get("whisper", 0)))
        self.logs = chain_len + 1
        self.logs_clean_step = 0
        self.traced_started = "mon" in self.sec
        self.trace_elapsed = 0.0
        self.pause_until = 0.0
        self.acted = False
        self.busted = False
        self.finished = False
        self.events = []
        self.cuts = 0
        if login:
            self.state["pass"] = "open"

    # --- Zustand ---------------------------------------------------------------------------
    @property
    def hops(self):
        return self.chain_len + 1

    @property
    def trace_total(self):
        return self.per_hop * self.hops

    def trace_fraction(self):
        return min(1.0, self.trace_elapsed / self.trace_total)

    def traced_hops(self):
        return min(self.hops, int(self.trace_elapsed / self.per_hop))

    def free_slots(self):
        return self.slots - len(self.running)

    def open_all(self):
        return all(self.state[k] == "open" for k in self.sec if k != "mon")

    def can_act(self):
        return self.open_all() and "act" not in self.running and not self.acted and not self.finished

    # --- Befehle ---------------------------------------------------------------------------
    def start_tool(self, key, now):
        """Gibt None zurück oder den Grund der Ablehnung."""
        if self.finished:
            return "done"
        if key == "logs":
            if self.tools.get("logs", 0) < 1:
                return "notool"
            if "logs" in self.running:
                return "busy"
            if self.logs <= 0:
                return "nologs"
            if self.free_slots() <= 0:
                return "slots"
            self.running["logs"] = now + self._log_step()
            return None
        if key not in self.sec:
            return "nosec"
        if self.state[key] != "locked":
            return "busy"
        if self.tools.get(key, 0) < self.sec[key]:
            return "weak"
        if self.free_slots() <= 0:
            return "slots"
        self.state[key] = "running"
        self.running[key] = now + balance.tool_seconds(self.sec[key], self.cpu, self.cpu_cond)
        return None

    def _log_step(self):
        return balance.LOG_SECONDS / (1.0 + 0.3 * self.cpu)

    def act(self, now):
        if not self.can_act():
            return "locked" if not self.open_all() else "busy"
        if self.free_slots() <= 0:
            return "slots"
        self.running["act"] = now + balance.ACTION_SECONDS
        return None

    def cut(self, now):
        """Einen Sprung kappen: Rückverfolgung beginnt neu, laufende Werkzeuge brechen ab."""
        if self.chain_len < 1 or self.finished:
            return False
        self.chain_len -= 1
        self.cuts += 1
        self.trace_elapsed = 0.0
        for key in list(self.running):
            if key in self.state:
                self.state[key] = "locked"
            del self.running[key]
        self.events.append("cut")
        return True

    def force_open(self, key):
        """Mini-Rätsel gelöst: Sicherung sofort offen."""
        if key in self.state and self.state[key] == "locked":
            self.state[key] = "open"
            self.events.append("open:" + key)
            return True
        return False

    def penalty(self, seconds):
        """Fehlversuch beim Rätsel: die Rückverfolgung gewinnt Zeit."""
        if self.traced_started:
            self.trace_elapsed += seconds
        self.events.append("riddle_fail")

    def disconnect(self):
        self.finished = True
        self.running.clear()

    # --- Zeit ------------------------------------------------------------------------------
    def tick(self, now):
        """Setzt den Zustand auf `now` fort. Erzeugt Ereignisse in self.events."""
        if self.finished:
            return
        if self.traced_started and not self.busted:
            active = now - max(self.last, self.pause_until)
            if active > 0:
                self.trace_elapsed += active
        while True:
            due = sorted((end, key) for key, end in self.running.items() if end <= now)
            if not due:
                break
            end, key = due[0]
            if key == "act":
                del self.running[key]
                self.acted = True
                self.events.append("acted")
                if not self.traced_started:
                    self.traced_started = True
                    self.events.append("alarm")
            elif key == "logs":
                self.logs = max(0, self.logs - 1)
                self.events.append("log")
                if self.logs > 0:
                    self.running["logs"] = end + self._log_step()
                else:
                    del self.running["logs"]
            else:
                del self.running[key]
                self.state[key] = "open"
                self.events.append("open:" + key)
                if key == "mon":
                    self.pause_until = end + balance.MONITOR_SILENCE
        self.last = now
        if self.traced_started and self.trace_elapsed >= self.trace_total:
            self.busted = True
            self.finished = True
            self.events.append("busted")

    def result(self):
        return {"acted": self.acted, "busted": self.busted, "open_logs": self.logs,
                "seconds": int(self.last - self.start), "cuts": self.cuts}
