from configparser import ConfigParser
from pprint import pprint
from urllib.parse import urlsplit
from fleurop_api import FleuropAPI, FleuropAPIError


# Konfiguration einlesen
config = ConfigParser(interpolation=None)

with open("/etc/fleurop.conf", encoding="utf-8") as file:
    config.read_file(file)

fleurop = config["fleurop"]

api = FleuropAPI(
    base_url=fleurop["base_url"],
    partner=fleurop["partner"],
    username=fleurop["username"],
    password=fleurop["password"],
    device_id=fleurop["device_id"],
)

# Ausschließlich Testumgebung zulassen
server = urlsplit(api.BASE_URL)

if server.scheme != "https" or server.hostname not in (
    "merkurportaltest.fleurop.de",
    "merkurportal.fleurop.de",
):
    raise SystemExit("ABBRUCH: Unbekannter Fleurop-Server!")

is_test = server.hostname == "merkurportaltest.fleurop.de"

if is_test:
    print("TESTSYSTEM - Alle Funktionen verfügbar")
else:
    print("PRODUKTIVSYSTEM - Nur Abfragen erlaubt")

operator = api.DEVICE_ID

print("=" * 50)
print("FLEUROP API TESTCENTER")
print("=" * 50)
print("Server:", server.hostname)
print("Device:", api.DEVICE_ID)

try:
    api.login()
    print("Login: OK")
except FleuropAPIError as error:
    raise SystemExit(str(error))


while True:
    print("""
========================================
1 - Gutschein abfragen
2 - Gutschein einlösen
3 - Gutschein aufladen
4 - Gutschein verkaufen
5 - Gutschein einlesen (readin)
6 - Gutschein einlösen (redeem_type)
0 - Beenden
========================================
""")

    try:
        choice = input("Auswahl: ").strip()

        if choice == "0":
            break

        if choice not in ("1", "2", "3", "4", "5", "6"):
            print("Ungültige Auswahl.")
            continue

        if not is_test and choice in ("2", "3", "4", "6"):
            print("Buchungen im Produktivsystem gesperrt!")
            continue

        card_id = input("Gutscheinnummer: ").strip()

        if not card_id:
            continue

        if choice == "1":
            print("\n--- CHECK ---")

            result = api.check_card(card_id)

        elif choice == "2":
            print("\n--- REDEEM ---")

            result = api.redeem(
                card_id=card_id,
                operator=operator,
            )

        elif choice == "3":
            print("\n--- RECHARGE ---")

            card_type = input("Kartenart: ").strip()
            value_cent = input("Betrag in Cent: ").strip()

            result = api.recharge(
                card_id=card_id,
                card_type=card_type,
                value_cent=value_cent,
                operator=operator,
            )

        elif choice == "4":
            print("\n--- SELL ---")

            ean = input("EAN : ").strip()

            result = api.sell(
                card_id=card_id,
                ean=ean,
                operator=operator,
            )

        elif choice == "5":
            print("\n--- READIN ---")

            ean = input("EAN (optional): ").strip()
            card_type = input("Kartenart: ").strip()

            result = api.read_card(
                card_id=card_id,
                card_type=card_type,
                operator=operator,
                ean=ean,
            )

        elif choice == "6":
            print("\n--- REDEEM_TYPE ---")
            card_type = input("Kartenart: ").strip()
            value_cent = input("Betrag in Cent: ").strip()

            result = api.redeem_type(
                card_id=card_id,
                card_type=card_type,
                operator=operator,
                value_cent=value_cent,
            )

        print("\n--- API RESPONSE ---")
        pprint(result, sort_dicts=False)

        if choice in ("2", "3", "4"):
            print("\n--- CHECK AFTER TRANSACTION ---")
            pprint(
                api.check_card(card_id),
                sort_dicts=False,
            )

    except FleuropAPIError as error:
        print("\nFEHLER:", error)

    except (KeyboardInterrupt, EOFError):
        print()
        break

print("\nTestcenter beendet.")