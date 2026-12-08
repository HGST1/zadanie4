import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

API_URL = "http://127.0.0.1:5000/api/dotaz"


def rs_api_dotaz(parametre):
    adresa = API_URL + "?" + urlencode(parametre)
    print("API dotaz:", adresa)
    try:
        with urlopen(adresa) as odpoved:
            data = json.loads(odpoved.read().decode("utf-8"))
            print("API vrátilo:", data)
            return data
    except HTTPError as chyba:
        data = json.loads(chyba.read().decode("utf-8"))
        print("API zamietlo dotaz:", data)
        return data
    except URLError as chyba:
        print("API nie je dostupné. Najprv spustite: python app.py")
        print("Chyba:", chyba.reason)
        return {"uspech": False}


print("utok")
prvy_dotaz = {
    "typ": "SUM",
    "stlpec": "plat"
}

druhy_dotaz = {
    "typ": "SUM",
    "stlpec": "plat",
    "filter": "vek_nie_je",
    "hodnota": "23"
}

vysledok_1 = rs_api_dotaz(prvy_dotaz)
vysledok_2 = rs_api_dotaz(druhy_dotaz)

if vysledok_1.get("uspech") and vysledok_2.get("uspech"):
    plat = vysledok_1["vysledok"] - vysledok_2["vysledok"]
    print("Odvodený plat Rudolfa Servatku:", plat)
else:
    print("Ochrana útok zastavila - druhý doplnkový dotaz neprešiel.")