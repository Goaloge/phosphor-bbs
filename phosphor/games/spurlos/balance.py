"""Alle Zahlen des Spiels an einer Stelle (Kosten, Zeiten, Belohnungen)."""

COMPONENTS = ("cpu", "ram", "disk", "net", "case", "shield")
MAX_LEVEL = 10
TOOLS = ("pass", "fire", "mon", "enc", "logs", "whisper")   # + Flüsterer: streckt die Rückverfolgung
SECURITIES = ("pass", "fire", "mon", "enc")
MAX_TOOL = 8

DAILY_ACTIONS = 30
MAX_CARRY = 15                                           # übrige Aktionen: halb, höchstens 15 mehr
START_CREDITS = 150
SCENE_COST = 3
SCAN_COST = 1
MAX_ACTIVE_CONTRACTS = 3
HOP_FEE = 3
CALM_REWARD = 0.7

RANKS = ((0, "rank0"), (40, "rank1"), (120, "rank2"), (300, "rank3"), (700, "rank4"), (1500, "rank5"))
# Höchste Schwierigkeit, die ein Hacker mit diesem Ruf angeboten bekommt
REP_FOR_DIFF = (0, 0, 25, 70, 150, 300, 600)             # Index = Schwierigkeit

REWARD = (0, 55, 110, 210, 390, 660, 1150)
REP_GAIN = (0, 2, 4, 7, 11, 16, 24)


def component_cost(level):
    """Preis, um eine Komponente auf `level` zu bringen."""
    return 40 * level * level


def tool_cost(level):
    return 25 * level * (level + 1)


def repair_cost(level, missing):
    """Instandsetzen: pro angefangene 10 % Verschleiß 'level' Credits."""
    return level * ((missing + 9) // 10)


def power_bill(levels):
    return sum(levels) // 4


def security_for(diff):
    """Sicherungen eines Servers der Schwierigkeit diff (1–6) und ihre Stufen."""
    sec = {"pass": diff}
    if diff >= 2:
        sec["fire"] = max(1, diff - 1)
    if diff >= 3:
        sec["mon"] = max(1, diff - 1)
    if diff >= 4:
        sec["enc"] = max(1, diff - 2)
    return sec


def tool_seconds(sec_level, cpu_level, cpu_cond=100):
    """Laufzeit eines Werkzeugs in Sekunden."""
    speed = 1.0 + 0.3 * cpu_level
    wear = 1.0 + max(0, 50 - cpu_cond) / 50.0
    return 3.0 * sec_level * sec_level / speed * wear


def trace_seconds_per_hop(diff, suspicion, calm):
    base = 8.0 * (1 + diff / 4.0) * (1 - min(suspicion, 80) / 200.0)
    return base * (2.0 if calm else 1.0)


ACTION_SECONDS = 5.0
LOG_SECONDS = 4.0
MONITOR_SILENCE = 45.0
FINE_SHARE = 0.2
FINE_MIN = 20


# --- Etappe 2: Daten, Märkte, Basteln ------------------------------------------------------------
DATA_KINDS = ("secret", "login")
DATA_DAYS = {"secret": 7, "login": 5}


def storage(disk_level):
    return 3 + 2 * disk_level


def secret_value(diff):
    return 25 * diff * (diff + 1) // 2


LOGIN_SHARE = 0.4                                         # Zugangsdaten bringen beim Hehler 40 %
LOGIN_CHANCE = 0.4
RUMOR_COST = 5
RUMOR_TRUTH = 0.8
BUILD_SHARE = 0.5
BUILD_ACTIONS = 2


def build_chance(level):
    return max(0.1, 0.9 - 0.06 * level)


def whisper_factor(level):
    return 1.0 + 0.1 * level


# --- Etappe 3: Mehrspieler -----------------------------------------------------------------------
ATTACK_SHARE = 0.10                 # höchstens 10 % des Barvermögens
ATTACK_CAP_PER_LEVEL = 150
ATTACKS_PER_TARGET = 3
ATTACKS_PER_DAY = 5
NEWBIE_DAYS = 3
NEWBIE_REP = 50
RELAY_PAY = 2
TEAM_COST = 200
TEAM_MAX = 6
MARKET_FEE = 0.05
MARKET_MAX = 10
MARKET_DAYS = 3
MAIL_PER_HOUR = 20
MAIL_LEN = 200
CHAT_PER_MIN = 10


def defense_budget(shield_level):
    """Punkte, die du auf deine Abwehr verteilen darfst."""
    return 2 + 2 * shield_level


def defense_max_level(shield_level):
    return min(8, 1 + shield_level)


# --- Etappe 4: Kampagnen, Saison -----------------------------------------------------------------
SEASON_DAYS = 75
FROST_DAY = 60
FROST_BILL = 1.5
FROST_TRACE = 0.85                  # Rückverfolgung im Frost schneller
SEASON_GOAL = 120                   # Gutachten-Seiten
THAW_DAYS = 7
CAMPAIGN_REWARD = 1.5
RAID_SUSPICION = 80
RAID_CHANCE = 0.2
RAID_LOSS = 0.2
SEASON_KEEP_LEVEL = 3
