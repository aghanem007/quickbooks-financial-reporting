"""Read-only QuickBooks Online client. Keep token pairs in the OS keyring."""

import json
import logging
import os
import time
from hashlib import sha256
from pathlib import Path

import keyring
import requests
from filelock import FileLock

TOKEN_URL = "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"
HOSTS = {"sandbox": "sandbox-quickbooks.api.intuit.com", "production": "quickbooks.api.intuit.com"}
SERVICE = "quickbooks-financial-reporting"
LOG = logging.getLogger(__name__)


class ReportError(Exception):
    """Messages safe to show on the console."""


class QBClient:
    def __init__(self):
        env = os.getenv("QB_ENV", "sandbox")
        self.realm = os.getenv("REALM_ID", "")
        self.client_id = os.getenv("CLIENT_ID")
        self.secret = os.getenv("CLIENT_SECRET")
        if env not in HOSTS or not self.realm.isascii() or not self.realm.isdigit():
            raise ReportError("Check QB_ENV and numeric REALM_ID.")
        if not self.client_id or not self.secret:
            raise ReportError("Set CLIENT_ID and CLIENT_SECRET.")
        self.url = f"https://{HOSTS[env]}/v3/company/{self.realm}"
        self.key = sha256(f"{env}:{self.realm}:{self.client_id}".encode()).hexdigest()
        self.session = requests.Session()
        self.session.headers["Accept"] = "application/json"

    def _tokens(self, expired=None):
        # Serialize refreshes across processes and reread after acquiring the lock.
        lock = Path.home() / ".quickbooks-reporting" / (self.key + ".lock")
        lock.parent.mkdir(mode=0o700, exist_ok=True)
        with FileLock(str(lock), timeout=45):
            cached = keyring.get_password(SERVICE, self.key)
            if cached:
                pair = json.loads(cached)
                access, refresh = pair["access_token"], pair["refresh_token"]
            else:
                access, refresh = os.getenv("ACCESS_TOKEN"), os.getenv("REFRESH_TOKEN")
            if not refresh:
                raise ReportError("Set REFRESH_TOKEN for the initial connection.")
            if access and access != expired:
                return access
            result = self.session.post(
                TOKEN_URL,
                auth=(self.client_id, self.secret),
                data={"grant_type": "refresh_token", "refresh_token": refresh},
                timeout=(5, 25),
                allow_redirects=False,
            )
            if result.status_code != 200:
                raise ReportError(
                    f"Token refresh failed (HTTP {result.status_code}). Check authorization."
                )
            data = result.json()
            if not all(
                isinstance(data.get(k), str) and data[k] for k in ("access_token", "refresh_token")
            ):
                raise ReportError("Incomplete OAuth response.")
            keyring.set_password(
                SERVICE,
                self.key,
                json.dumps({k: data[k] for k in ("access_token", "refresh_token")}),
            )
            return data["access_token"]

    def _get(self, path, params=None):
        access = self._tokens()
        refreshed = False
        retries = 0
        while True:
            delay = 2**retries
            try:
                response = self.session.get(
                    self.url + path,
                    params=params,
                    headers={"Authorization": f"Bearer {access}"},
                    timeout=(5, 30),
                    allow_redirects=False,
                )
            except (requests.Timeout, requests.ConnectionError):
                if retries >= 3:
                    raise ReportError("QuickBooks connection failed.") from None
            else:
                status = response.status_code
                if status == 401 and not refreshed:
                    access = self._tokens(expired=access)
                    refreshed = True
                    continue
                if status == 200:
                    payload = response.json()
                    if not isinstance(payload, dict) or "Fault" in payload:
                        raise ReportError("QuickBooks returned a fault or invalid response.")
                    return payload
                if status not in (408, 429, 500, 502, 503, 504) or retries >= 3:
                    raise ReportError(f"QuickBooks request failed (HTTP {status}).")
                wait = response.headers.get("Retry-After", "")
                if wait.isdigit():
                    delay = max(delay, min(60, int(wait)))
                elif status == 429:
                    delay = 60
            retries += 1
            LOG.warning("Retrying QuickBooks read in %ss (retry %d/3)", delay, retries)
            time.sleep(delay)

    def company(self):
        return self._get("/companyinfo/" + self.realm)["CompanyInfo"]["CompanyName"]

    def report(self, name, start, end, basis):
        params = {"start_date": start, "end_date": end, "summarize_column_by": "Total"}
        if basis and name != "CashFlow":
            params["accounting_method"] = basis.title()
        return self._get("/reports/" + name, params)
