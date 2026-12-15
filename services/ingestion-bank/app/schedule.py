"""Synchro automatique dans bank-api : comptes DSP2 et sites des banques, toutes les BANK_SYNC_HOURS heures.

Désactivée si BANK_SYNC_HOURS est vide ou 0 (installations où un cron ou un CronJob lance déjà la synchro).
L'échéance est calculée depuis la dernière synchro en base : un redémarrage ou un ordinateur en veille ne
provoque ni synchro en double, ni synchro oubliée.
"""
import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone

from . import enablebanking as eb
from . import store
from . import webbank as wb

log = logging.getLogger("bank.schedule")
MIN_HOURS = 6          # la DSP2 limite les lectures sans présence de l'utilisateur à 4 par jour
CHECK_SECONDS = 300


def interval() -> timedelta | None:
    try:
        hours = float(os.environ.get("BANK_SYNC_HOURS") or 0)
    except ValueError:
        log.warning("BANK_SYNC_HOURS invalide : synchro automatique désactivée")
        return None
    return timedelta(hours=max(hours, MIN_HOURS)) if hours > 0 else None


def due(last_sync: datetime | None, last_try: datetime | None, every: timedelta, now: datetime) -> bool:
    """last_try évite de réessayer en boucle quand la synchro échoue."""
    last = max((d for d in (last_sync, last_try) if d), default=None)
    return last is None or now - last >= every


def tick(every: timedelta, tries: dict, lock: threading.Lock):
    now = datetime.now(timezone.utc)
    with store.connect() as c:
        dsp2 = c.execute("""SELECT count(*) AS n, max(last_sync_at) AS last FROM bank_sessions
                            WHERE status = 'active' AND valid_until > now()""").fetchone()
        sites = c.execute("SELECT bank, last_sync_at FROM bank_web_sessions WHERE session_enc IS NOT NULL").fetchall()
    jobs = [("dsp2", dsp2["last"], eb.run_sync)] if dsp2["n"] else []
    jobs += [(s["bank"], s["last_sync_at"], lambda b=s["bank"]: wb.sync(b)) for s in sites if s["bank"] in wb.BANKS]
    for name, last, run in jobs:
        if not due(last, tries.get(name), every, now):
            continue
        tries[name] = now
        try:
            with lock:
                run()
            log.info("synchro automatique %s terminée", name)
        except Exception as e:      # jamais de détail : il peut contenir des données bancaires
            log.warning("synchro automatique %s : %s", name, type(e).__name__)


def start(lock: threading.Lock):
    every = interval()
    if not every:
        return

    def loop():
        tries: dict = {}
        while True:
            time.sleep(CHECK_SECONDS)
            try:
                tick(every, tries, lock)
            except Exception as e:
                log.warning("synchro automatique reportée : %s", type(e).__name__)

    threading.Thread(target=loop, daemon=True, name="bank-sync").start()
