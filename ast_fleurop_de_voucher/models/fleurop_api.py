"""Fleurop MerkurPortal REST-API Client für Odoo 19."""

import requests
from urllib.parse import quote
from decimal import Decimal, InvalidOperation


class FleuropAPIError(Exception):
    """Fehler bei einer Fleurop-API-Anfrage."""


class FleuropAPI:
    BASE_URL = "https://merkurportal.fleurop.de/mprest/REDACTED_SYSTEM_ID/"
    DEVICE_ID = "REDACTED_DEVICE_ID"

    def __init__(self, partner, username, password):
        self.partner = str(partner)
        self.username = username
        self.password = password
        self.token = None
        self.session = requests.Session()

    def _request(self, method, endpoint, params=None):
        url = self.BASE_URL.rstrip("/") + "/" + endpoint.lstrip("/")

        try:
            response = self.session.request(
                method=method,
                url=url,
                params=params if method == "GET" else None,
                data=params if method == "POST" else None,
                timeout=(5, 15),
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise FleuropAPIError(
                f"HTTP-/Verbindungsfehler bei Fleurop: {exc}"
            ) from exc

        try:
            result = response.json()
        except ValueError as exc:
            raise FleuropAPIError(
                f"Fleurop liefert kein gültiges JSON "
                f"(HTTP {response.status_code}, "
                f"Content-Type: {response.headers.get('Content-Type')})."
            ) from exc

        if not isinstance(result, dict):
            raise FleuropAPIError(
                "Unerwartetes Antwortformat von Fleurop."
            )

        return result

    def login(self):
        """Authentifizieren und Token speichern."""
        result = self._request(
            "POST",
            "auth",
            {
                "partner": self.partner,
                "username": self.username,
                "password": self.password,
                "deviceID": self.DEVICE_ID,
            },
        )

        if result.get("statusCode") != "OK":
            raise FleuropAPIError(
                result.get("statusMessage")
                or f"Fleurop-Login fehlgeschlagen: "
                   f"{result.get('statusCode')}"
            )

        token = result.get("token")

        if not token:
            raise FleuropAPIError(
                "Fleurop meldet OK, liefert aber keinen Token."
            )

        self.token = str(token)
        return True

    def check_card(self, card_id):
        """Gutschein prüfen und Fleurop-Antwort zurückgeben."""
        if not card_id:
            raise FleuropAPIError("Keine Gutscheinnummer angegeben.")

        if not self.token:
            self.login()

        result = self._check_card_request(card_id)

        if result.get("statusCode") == "LOGIN_REQUIRED":
            self.token = None
            self.login()
            result = self._check_card_request(card_id)

        if result.get("statusCode") != "OK":
            raise FleuropAPIError(
                result.get("statusMessage")
                or f"Gutscheinprüfung fehlgeschlagen: "
                   f"{result.get('statusCode')}"
            )

        return result

    def _check_card_request(self, card_id):
        token = quote(self.token, safe="")
        return self._request(
            "GET",
            f"{token}/check/detail",
            {"cardID": str(card_id)},
        )

    def close(self):
        """HTTP-Session schließen."""
        self.session.close()

    @staticmethod
    def get_card_value(result):
        """Gutscheinwert aus bonusCardData ermitteln."""
        for item in result.get("bonusCardData", []):
            if "Wert" in item:
                raw = str(item["Wert"]).strip()
                try:
                    return Decimal(raw.replace(",", "."))
                except InvalidOperation as exc:
                    raise FleuropAPIError(
                        f"Ungültiger Fleurop-Gutscheinwert: {raw}"
                    ) from exc

        raise FleuropAPIError(
            "Fleurop hat keinen Gutscheinwert geliefert."
        )


    def _authenticated_request(self, method, endpoint, params=None):
        """API-Anfrage mit automatischer Token-Erneuerung."""
        if not self.token:
            self.login()

        def execute():
            token = quote(self.token, safe="")
            return self._request(
                method,
                f"{token}/{endpoint}",
                params,
            )

        result = execute()

        if result.get("statusCode") == "LOGIN_REQUIRED":
            self.token = None
            self.login()
            result = execute()

        if result.get("statusCode") != "OK":
            raise FleuropAPIError(
                f"Fleurop-Fehler: "
                f"statusCode={result.get('statusCode')!r}, "
                f"statusMessage={result.get('statusMessage')!r}"
            )

        return result

    def sell(self, card_id, ean, operator):
        """Gutschein bei Fleurop verkaufen."""
        if not card_id or not operator:
            raise FleuropAPIError(
                "Verkauf benötigt cardID, ean und operator."
            )

        return self._authenticated_request(
            "POST",
            "sell",
            {
                "ean": str(ean),
                "cardID": str(card_id),
                "operator": str(operator),
            },
        )

    def redeem(self, card_id, operator):
        """Fleurop-Gutschein vollständig einlösen."""
        if not card_id or not operator:
            raise FleuropAPIError(
                "Einlösung benötigt cardID und operator."
            )

        return self._authenticated_request(
            "POST",
            "redeem",
            {
                "cardID": str(card_id),
                "operator": str(operator),
            },
        )



# import requests
# from urllib.parse import quote


# class FleuropAPIError(Exception):
#     """Fehler bei der Kommunikation mit Fleurop."""


# class FleuropAPI:
#     """Client für die Fleurop-MerkurPortal-Schnittstelle."""

#     BASE_URL = "https://merkurportal.fleurop.de/mprest/REDACTED_SYSTEM_ID/"
#     DEVICE_ID = "REDACTED_SYSTEM_ID"

#     def __init__(self, partner, username, password):
#         self.partner = str(partner)
#         self.username = username
#         self.password = password
#         self.token = None
#         self.session = requests.Session()

#     def _request(self, method, endpoint, params=None):
#         url = self.BASE_URL.rstrip("/") + "/" + endpoint.lstrip("/")

#         try:
#             response = self.session.request(
#                 method=method,
#                 url=url,
#                 params=params if method == "GET" else None,
#                 data=params if method == "POST" else None,
#                 timeout=(5, 15),
#             )
#             response.raise_for_status()
#             result = response.json()
#         except requests.RequestException as exc:
#             raise FleuropAPIError(
#                 f"Verbindungsfehler bei Fleurop: {exc}"
#             ) from exc
#         except ValueError as exc:
#             raise FleuropAPIError(
#                 "Fleurop hat kein gültiges JSON zurückgegeben."
#             ) from exc

#         if not isinstance(result, dict):
#             raise FleuropAPIError("Unerwartetes Fleurop-Antwortformat.")

#         return result

#     def login(self):
#         result = self._request(
#             "POST",
#             "auth",
#             {
#                 "partner": self.partner,
#                 "username": self.username,
#                 "password": self.password,
#                 "deviceID": self.DEVICE_ID,
#             },
#         )

#         if result.get("statusCode") != "OK":
#             raise FleuropAPIError(
#                 result.get("statusMessage") or "Fleurop-Login fehlgeschlagen."
#             )

#         self.token = result.get("token")
#         if not self.token:
#             raise FleuropAPIError(
#                 "Fleurop meldet OK, liefert aber keinen Token."
#             )

#         return True

#     def check_card(self, card_id):
#         if not card_id:
#             raise FleuropAPIError("Keine Gutscheinnummer angegeben.")

#         if not self.token:
#             self.login()

#         endpoint = (
#             f"{quote(str(self.token), safe='')}/check/detail"
#         )

#         result = self._request(
#             "GET",
#             endpoint,
#             {"cardID": str(card_id)},
#         )

#         if result.get("statusCode") == "LOGIN_REQUIRED":
#             self.token = None
#             self.login()
#             endpoint = f"{quote(str(self.token), safe='')}/check/detail"
#             result = self._request(
#                 "GET", endpoint, {"cardID": str(card_id)}
#             )

#         if result.get("statusCode") != "OK":
#             raise FleuropAPIError(
#                 result.get("statusMessage") or "Gutscheinprüfung fehlgeschlagen."
#             )

#         return result
