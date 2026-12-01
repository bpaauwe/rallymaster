"""Slow down password guessing on sign-in (from the photo-rally app).

Failed attempts are kept in the database (so every worker process sees them) and counted in a
sliding window. Two limits apply, and either one blocks further attempts until enough old
failures have aged out:
  - 5 failures from one address, whatever accounts were tried (stops one machine guessing);
  - 10 failures against one account from anywhere (stops guessing spread across many addresses).
Attempts made while locked out are not recorded, so persisting can't extend the lockout. The
right password is refused too while locked out.

Behind a proxy, every visitor can look like the proxy's own address; set RALLY_TRUST_PROXY=1
only when exactly one proxy sits in front of the app and sets X-Forwarded-For.
"""
import time

from flask import request

import db

WINDOW_S = 15 * 60
MAX_PER_IP = 5
MAX_PER_EMAIL = 10


def client_ip():
    return request.remote_addr or "unknown"


def locked_seconds(email, ip, now=None):
    """Seconds until another attempt is allowed (0: allowed now)."""
    now = int(time.time() if now is None else now)
    cut = now - WINDOW_S
    ip_times = [r["ts"] for r in db.all("SELECT ts FROM login_failures WHERE ip = ? AND ts > ? ORDER BY ts", ip, cut)]
    email_times = [r["ts"] for r in db.all("SELECT ts FROM login_failures WHERE email = ? AND ts > ? ORDER BY ts",
                                           email.lower(), cut)]
    wait = 0
    # Locked while the count is at the limit; it drops below when the Nth most recent failure ages out
    if len(ip_times) >= MAX_PER_IP:
        wait = max(wait, ip_times[-MAX_PER_IP] + WINDOW_S - now)
    if len(email_times) >= MAX_PER_EMAIL:
        wait = max(wait, email_times[-MAX_PER_EMAIL] + WINDOW_S - now)
    return max(0, wait)


def record_failure(email, ip, now=None):
    now = int(time.time() if now is None else now)
    db.get().execute("DELETE FROM login_failures WHERE ts <= ?", (now - WINDOW_S,))     # keep the table tiny
    db.run("INSERT INTO login_failures (email, ip, ts) VALUES (?, ?, ?)", email.lower(), ip, now)


def clear_ip(ip):
    db.run("DELETE FROM login_failures WHERE ip = ?", ip)


def lock_message(seconds):
    minutes = max(1, -(-seconds // 60))
    return f"Too many failed sign-in attempts. Try again in about {minutes} minute{'s' if minutes != 1 else ''}."
