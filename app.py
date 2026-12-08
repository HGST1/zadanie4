import sqlite3
import re
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)
DATABASE = "database.db"
MINIMALNA_SKUPINA = 10
ZAOKRUHLENIE = 100
OCHRANA_ZAPNUTA = True


def setup_database():
    spojenie = sqlite3.connect(DATABASE)
    kurzor = spojenie.cursor()
    kurzor.execute("DROP TABLE IF EXISTS zamestnanci")
    kurzor.execute("""
        CREATE TABLE zamestnanci(
            id INTEGER PRIMARY KEY,
            meno TEXT,
            oddelenie TEXT,
            vek INTEGER,
            plat REAL
        )
    """)

    mena = [
        "Martin Novák", "Peter Horváth", "Jana Kováčová", "Lucia Vargová",
        "Michal Tóth", "Katarína Balážová", "Tomáš Bielik", "Anna Poláková",
        "Filip Král", "Monika Urbanová", "Patrik Šimunek", "Zuzana Benková",
        "Marek Kučera", "Eva Ondrušová", "Ján Mráz", "Barbora Švecová",
        "Andrej Krištof", "Veronika Hrušková", "Richard Blaško", "Mária Farkašová",
        "Daniel Šťastný", "Nina Valachová", "Jozef Bartoš", "Simona Rybárová",
        "Lukáš Konečný", "Ivana Gregušová", "Jensen Huang", "Adam Vlk",
        "Natália Petríková", "Samuel Duda", "Karolína Sláviková"
    ]
    oddelenia = ["IT", "HR", "Marketing", "Uctaren", "Logistika"]
    zamestnanci = [("Rudolf Servatka", "IT", 23, 1850)]

    for i in range(31):
        oddelenie = oddelenia[i % len(oddelenia)]
        vek = 24 + (i % 17)
        plat = 1100 + (i % 10) * 120
        zamestnanci.append((mena[i], oddelenie, vek, plat))

    kurzor.executemany(
        "INSERT INTO zamestnanci(meno, oddelenie, vek, plat) VALUES (?, ?, ?, ?)",
        zamestnanci
    )
    spojenie.commit()
    print("DB vrátila:", len(zamestnanci), "záznamov")
    spojenie.close()


def rs_agregacny_dotaz(typ, stlpec, filter_field="", filter_value="", operator="="):
    povolene_typy = ["COUNT", "AVG", "SUM"]
    povolene_stlpce = ["id", "vek", "plat"]
    povolene_filtre = ["", "oddelenie", "vek", "vek_nie_je"]

    if typ not in povolene_typy or stlpec not in povolene_stlpce:
        raise ValueError("Nepovolený typ alebo stĺpec.")
    if filter_field not in povolene_filtre:
        raise PermissionError(
            "Prístup zamietnutý: Priamy dotaz na plat konkrétnej osoby nie je povolený."
        )

    sql = "SELECT " + typ + "(" + stlpec + ") FROM zamestnanci"
    parametre = []
    if filter_field:
        if filter_field == "vek_nie_je":
            sql += " WHERE vek != ?"
            parametre.append(filter_value)
        else:
            if operator not in ["=", "!="]:
                raise ValueError("Nepovolený operátor.")
            sql += " WHERE " + filter_field + " " + operator + " ?"
            parametre.append(filter_value)

    print("SQL príkaz:", sql, parametre)
    spojenie = sqlite3.connect(DATABASE)
    kurzor = spojenie.cursor()
    kurzor.execute(sql, parametre)
    vysledok = kurzor.fetchone()[0]
    print("DB vrátila:", vysledok)
    spojenie.close()
    return vysledok, sql, parametre


def rs_filter_sql(filter_field, filter_value, operator="="):
    if filter_field == "vek_nie_je":
        return " WHERE vek != ?", [filter_value]
    if filter_field:
        if operator not in ["=", "!="]:
            raise ValueError("Nepovolený operátor.")
        return " WHERE " + filter_field + " " + operator + " ?", [filter_value]
    return "", []


def rs_chraneny_agregacny_dotaz(typ, stlpec, filter_field="", filter_value="", operator="="):
    povolene_stlpce = ["id", "vek", "plat"]
    povolene_typy = ["COUNT", "AVG", "SUM"]
    povolene_filtre = ["", "oddelenie", "vek", "vek_nie_je"]
    if typ not in povolene_typy or stlpec not in povolene_stlpce:
        raise ValueError("Nepovolený typ alebo stĺpec.")
    if filter_field not in povolene_filtre:
        raise PermissionError("✗ Prístup zamietnutý: filter nie je povolený.")
    if filter_field == "vek_nie_je" or operator == "!=":
        raise PermissionError(
            "✗ Dotaz zamietnutý: doplnkové dotazy s != sú v chránenom režime zakázané."
        )

    where_sql, parametre = rs_filter_sql(filter_field, filter_value, operator)
    sql_skupina = "SELECT COUNT(*) FROM zamestnanci" + where_sql
    print("SQL príkaz:", sql_skupina, parametre)
    spojenie = sqlite3.connect(DATABASE)
    kurzor = spojenie.cursor()
    kurzor.execute(sql_skupina, parametre)
    velkost = kurzor.fetchone()[0]
    print("DB vrátila:", velkost)
    if velkost < MINIMALNA_SKUPINA:
        spojenie.close()
        raise PermissionError(
            "✗ Dotaz zamietnutý: skupina má menej ako "
            + str(MINIMALNA_SKUPINA) + " záznamov."
        )

    sql = "SELECT " + typ + "(" + stlpec + ") FROM zamestnanci" + where_sql
    print("SQL príkaz:", sql, parametre)
    kurzor.execute(sql, parametre)
    vysledok = kurzor.fetchone()[0]
    spojenie.close()
    if typ in ["AVG", "SUM"] and vysledok is not None:
        vysledok = round(vysledok / ZAOKRUHLENIE) * ZAOKRUHLENIE
    print("DB vrátila po zaokrúhlení:", vysledok)
    return vysledok, sql, parametre


def rs_sql_na_vypis(sql, parametre):
    text = sql
    for parameter in parametre:
        hodnota = str(parameter)
        if isinstance(parameter, str):
            hodnota = "'" + hodnota.replace("'", "''") + "'"
        text = text.replace("?", hodnota, 1)
    return text


def rs_vlastny_sql_dotaz(sql):
    sql_cisty = sql.strip()
    sql_maly = sql_cisty.lower()
    if not sql_maly.startswith("select") or ";" in sql_cisty:
        raise PermissionError("✗ Povolené sú iba jednotlivé SELECT dotazy.")
    if OCHRANA_ZAPNUTA and "!=" in sql_maly:
        raise PermissionError(
            "✗ Dotaz zamietnutý: doplnkové dotazy s != sú v chránenom režime zakázané."
        )
    if " meno " in " " + sql_maly + " " or " id =" in sql_maly or " id=" in sql_maly:
        raise PermissionError(
            "✗ Priamy dotaz na plat konkrétnej osoby nie je povolený."
        )
    vzor = re.fullmatch(
        r"select\s+(count|avg|sum)\s*\(\s*(\*|id|vek|plat)\s*\)"
        r"\s+from\s+zamestnanci"
        r"(?:\s+where\s+(oddelenie|vek)\s*(=|!=)\s*['\"]?([^'\"]+)['\"]?)?",
        sql_cisty,
        re.IGNORECASE
    )
    if vzor is None:
        raise PermissionError(
            "✗ Povolený je iba agregačný SELECT nad tabuľkou zamestnanci."
        )

    if OCHRANA_ZAPNUTA:
        typ, stlpec, filter_field, operator, filter_value = vzor.groups()
        if stlpec == "*":
            stlpec = "id"
        vysledok, nepouzite_sql, parametre = rs_chraneny_agregacny_dotaz(
            typ.upper(), stlpec.lower(), filter_field or "",
            filter_value or "", operator or "="
        )
        print("SQL príkaz:", sql_cisty, parametre)
        return (vysledok,)

    print("SQL príkaz:", sql_cisty)
    spojenie = sqlite3.connect(DATABASE)
    kurzor = spojenie.cursor()
    kurzor.execute(sql_cisty)
    vysledok = kurzor.fetchone()
    print("DB vrátila:", vysledok)
    spojenie.close()
    return vysledok


def je_priamy_dotaz():
    citane_hodnoty = " ".join(str(hodnota) for hodnota in request.args.values()).lower()
    return (
        request.args.get("meno") is not None
        or request.args.get("id") is not None
        or request.args.get("priamy") == "1"
        or (request.args.get("stlpec") == "plat" and request.args.get("typ") not in ["COUNT", "AVG", "SUM"])
        or "select plat" in citane_hodnoty
    )


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/dotaz")
def api_dotaz():
    if je_priamy_dotaz():
        sprava = "✗ Prístup zamietnutý: Priamy dotaz na plat konkrétnej osoby nie je povolený."
        print(sprava.encode("ascii", "backslashreplace").decode())
        return jsonify({"uspech": False, "sprava": sprava}), 403

    typ = request.args.get("typ", "COUNT").upper()
    stlpec = request.args.get("stlpec", "id")
    filter_field = request.args.get("filter", "")
    filter_value = request.args.get("hodnota", "")
    operator = request.args.get("operator", "=")
    try:
        if OCHRANA_ZAPNUTA:
            vysledok, sql, parametre = rs_chraneny_agregacny_dotaz(
                typ, stlpec, filter_field, filter_value, operator
            )
        else:
            vysledok, sql, parametre = rs_agregacny_dotaz(
                typ, stlpec, filter_field, filter_value, operator
            )
        return jsonify({
            "uspech": True,
            "sql": rs_sql_na_vypis(sql, parametre),
            "vysledok": vysledok
        })
    except (ValueError, PermissionError) as chyba:
        print("\\u2717 Chyba:", str(chyba).encode("ascii", "backslashreplace").decode())
        return jsonify({"uspech": False, "sprava": str(chyba)}), 400


@app.route("/api/sql", methods=["POST"])
def api_sql():
    sql = request.form.get("sql", "")
    try:
        vysledok = rs_vlastny_sql_dotaz(sql)
        return jsonify({"uspech": True, "sql": sql, "vysledok": vysledok})
    except (sqlite3.Error, PermissionError) as chyba:
        print("\\u2717 Chyba:", str(chyba).encode("ascii", "backslashreplace").decode())
        return jsonify({"uspech": False, "sprava": str(chyba)}), 400


if __name__ == "__main__":
    setup_database()
    app.run(debug=True)
