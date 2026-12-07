"""Fleurop MerkurPortal REST-API Client für Odoo 19."""

import requests
from urllib.parse import quote
from decimal import Decimal, InvalidOperation


class FleuropAPIError(Exception):
    """Fehler bei einer Fleurop-API-Anfrage."""

class FleuropAPIUncertainError(FleuropAPIError):
    """Das Ergebnis einer API-Anfrage ist nicht gesichert."""
    pass

class FleuropAPI:
    def __init__(self, base_url, partner, username, password, device_id):
        self.BASE_URL = base_url.rstrip("/")
        self.DEVICE_ID = str(device_id)

        self.partner = str(partner)
        self.username = username
        self.password = password

        self.token = None
        self.card_list = []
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
                allow_redirects=False,
            )
            response.raise_for_status()

        except requests.RequestException as exc:
            raise FleuropAPIUncertainError(
                f"HTTP-/Verbindungsfehler bei Fleurop: "
                f"{type(exc).__name__}"
            ) from None

        if not 200 <= response.status_code < 300:
            raise FleuropAPIUncertainError(
                f"Unerwarteter HTTP-Status von Fleurop: "
                f"{response.status_code}"
            )

        try:
            result = response.json()

        except ValueError:
            raise FleuropAPIUncertainError(
                f"Fleurop liefert kein gültiges JSON "
                f"(HTTP {response.status_code}, "
                f"Content-Type: "
                f"{response.headers.get('Content-Type')})."
            ) from None

        if not isinstance(result, dict):
            raise FleuropAPIUncertainError(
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
        self.card_list = result.get("cardList", [])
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

    def get_card_status(self, card_id, card_type, operator, ean=""):
        """Gutschein einlesen, prüfen und Buchungsmöglichkeiten ermitteln."""

        readin = self.read_card(
            card_id=card_id,
            card_type=card_type,
            operator=operator,
            ean=ean,
        )

        check = self.check_card(card_id)

        status_message = check.get("statusMessage", "").strip()
        is_flexible = readin.get("isFlexible")
        card_ean = readin.get("ean") or ""

        value = self.get_card_value(check)

        if (
            not value.is_finite()
            or value < 0
            or value * 100 != (value * 100).to_integral_value()
        ):
            raise FleuropAPIError(
                "Ungültiger Fleurop-Gutscheinwert."
            )

        value_cent = int(value * 100)

        card_status = "unknown"
        booking_action = None

        if status_message == "Die Karte kann verkauft werden.":
            card_status = "sellable"

        elif status_message == "Die Karte kann eingelöst werden.":
            card_status = "redeemable"

        elif status_message == "Die Karte ist leer.":
            card_status = "empty"

        # Buchungslogik zunächst nur für getestete Kartenart 01.
        if str(card_type) == "01":

            if card_status == "sellable":

                if is_flexible is True and value_cent == 0:
                    booking_action = "recharge_type"

                elif (
                    is_flexible is False
                    and card_ean
                    and value_cent > 0
                ):
                    booking_action = "sell"

            elif card_status == "redeemable" and value_cent > 0:

                if is_flexible is True:
                    booking_action = "redeem_type"

                elif is_flexible is False:
                    booking_action = "redeem"

        return {
            "cardId": str(card_id),
            "cardType": str(card_type),
            "cardStatus": card_status,
            "bookingAction": booking_action,
            "ean": card_ean,
            "isFlexible": is_flexible,
            "valueCent": value_cent,
            "statusMessage": status_message,
            "actionList": readin.get("actionList", []),
            "bonusCardData": readin.get("bonusCardData", []),
            "isPrintable": readin.get("isPrintable", False),
            "readin": readin,
            "check": check,
        }

    def _authenticated_request(self, method, endpoint, params=None):
        """API-Anfrage mit kontrollierter Token-Erneuerung."""

        is_booking = endpoint in (
            "sell",
            "recharge_type",
            "redeem",
            "redeem_type",
        )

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

            if is_booking:
                raise FleuropAPIUncertainError(
                    "Fleurop verlangt während der Buchung "
                    "eine erneute Anmeldung. "
                    "Buchungsergebnis muss geprüft werden."
                )

            self.login()
            result = execute()

        status_code = result.get("statusCode")

        if not isinstance(status_code, str) or not status_code:
            raise FleuropAPIUncertainError(
                "Fleurop liefert keinen gültigen Statuscode."
            )

        if status_code != "OK":
            message = (
                f"Fleurop-Fehler: "
                f"statusCode={status_code!r}, "
                f"statusMessage={result.get('statusMessage')!r}"
            )

            if is_booking:
                raise FleuropAPIUncertainError(message)

            raise FleuropAPIError(message)

        return result
    
    def sell(self, card_id, ean, operator):
        """Gutschein bei Fleurop verkaufen."""
        if not card_id or not ean or not operator:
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

    def execute_booking(
        self,
        booking_action,
        card_id,
        card_type,
        ean,
        value_cent,
        operator,
    ):
        """Eine geprüfte Fleurop-Buchungsaktion ausführen."""

        if (
            type(value_cent) is not int
            or value_cent <= 0
        ):
            raise FleuropAPIError(
                "Ungültiger Buchungsbetrag."
            )

        if booking_action == "sell":
            if not ean:
                raise FleuropAPIError(
                    "Für den Festwertverkauf fehlt die EAN."
                )

            return self.sell(
                card_id=card_id,
                ean=ean,
                operator=operator,
            )

        if booking_action == "recharge_type":
            return self.recharge(
                card_id=card_id,
                card_type=card_type,
                value_cent=value_cent,
                operator=operator,
            )

        if booking_action == "redeem":
            return self.redeem(
                card_id=card_id,
                operator=operator,
            )

        if booking_action == "redeem_type":
            return self.redeem_type(
                card_id=card_id,
                card_type=card_type,
                value_cent=value_cent,
                operator=operator,
            )

        raise FleuropAPIError(
            "Unbekannte Fleurop-Buchungsaktion."
        )