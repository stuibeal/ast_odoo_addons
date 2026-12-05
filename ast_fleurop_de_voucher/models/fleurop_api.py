"""Fleurop MerkurPortal REST-API Client für Odoo 19."""

import requests
from urllib.parse import quote
from decimal import Decimal, InvalidOperation
from configparser import ConfigParser


class FleuropAPIError(Exception):
    """Fehler bei einer Fleurop-API-Anfrage."""


class FleuropAPI:
    def __init__(self, partner, username, password):
        config = ConfigParser(interpolation=None)

        with open("/etc/fleurop.conf", encoding="utf-8") as file:
            config.read_file(file)

        self.BASE_URL = config["fleurop"]["base_url"]
        self.DEVICE_ID = config["fleurop"]["device_id"]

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
            if endpoint != "auth":
                print("\n--- HTTP DEBUG ---")
                print("Method:", response.request.method)
                print("Endpoint:", endpoint.rsplit("/", 1)[-1])
                print("Content-Type:",
                        response.request.headers.get("Content-Type"))
                print("Body:", response.request.body)
                print("HTTP Status:", response.status_code)
                print("Response:", response.text)
                    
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
        print("CardList:", result.get("cardList"))
        print("Auth-Felder:", list(result.keys()))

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
    
    def recharge(self, card_id, card_type, value_cent, operator):
        """Fleurop-Gutschein aktivieren oder aufladen."""
        if not card_id or not operator:
            raise FleuropAPIError(
                "Aufladung benötigt cardID und operator."
            )

        return self._authenticated_request(
            "POST",
            "recharge_type",
            {
                "cardID": str(card_id),
                "type": str(card_type),
                "value": str(value_cent),
                "operator": str(operator),
            },
        )

    def read_card(self, card_id, card_type, operator, ean=""):
        """Fleurop-Gutschein einlesen."""
        if not card_id or not operator:
            raise FleuropAPIError(
                "Einlesen benötigt cardID und operator."
            )

        params = {}

        if ean and ean != "-":
            params["ean"] = str(ean)

        params.update({
            "cardID": str(card_id),
            "type": str(card_type),
            "operator": str(operator),
        })

        return self._authenticated_request(
            "POST",
            "card/readin",
            params,
        )

    def redeem_type(self, card_id, card_type, operator, value_cent):
        """Fleurop-Gutschein betragsbezogen einlösen."""
        if not card_id or not operator:
            raise FleuropAPIError(
                "Einlösung benötigt cardID und operator."
            )

        if not str(value_cent).isdigit() or int(value_cent) <= 0:
            raise FleuropAPIError(
                "Einlösebetrag muss positiv und in Cent angegeben sein."
            )

        return self._authenticated_request(
            "POST", "redeem_type", {
                "cardID": str(card_id),
                "type": str(card_type),
                "value": str(value_cent),
                "operator": str(operator),
            }
        )