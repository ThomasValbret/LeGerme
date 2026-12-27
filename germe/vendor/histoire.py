"""Une histoire qui se crée seule : des états, des règles, et des faits qui gardent leurs causes.

Chaque mois, les factions regardent leur situation et agissent. Tout fait modifie
le monde et note les faits qui l'ont rendu possible. Les missions naissent de ces
faits ; les choix du capitaine deviennent des faits à leur tour.

Le monde est un simple dictionnaire, sauvegardé tel quel.
"""

from hashlib import sha256

LIEU = {"ONU": "Terre", "Lune": "Lune", "Vénus": "Vénus", "Mars": "Mars", "Ceinture": "Ceinture"}
LE = {"ONU": "l'ONU", "Lune": "la Lune", "Vénus": "Vénus", "Mars": "Mars", "Ceinture": "la Ceinture"}
DE = {"ONU": "de l'ONU", "Lune": "de la Lune", "Vénus": "de Vénus", "Mars": "de Mars", "Ceinture": "de la Ceinture"}
A = {"ONU": "à l'ONU", "Lune": "à la Lune", "Vénus": "à Vénus", "Mars": "à Mars", "Ceinture": "à la Ceinture"}
SUR = {"ONU": "sur Terre", "Lune": "sur la Lune", "Vénus": "sur Vénus", "Mars": "sur Mars", "Ceinture": "dans la Ceinture"}
# faction : (ce qui lui manque, qui le lui vend, avec « de »)
BESOINS = {"ONU": ("métaux", "Ceinture", "de métaux"), "Lune": ("eau", "Ceinture", "d'eau"), "Vénus": ("pièces", "Mars", "de pièces"), "Mars": ("azote", "Vénus", "d'azote"), "Ceinture": ("vivres", "ONU", "de vivres")}
CHEFS = ("Adler", "Bose", "Castel", "Dumitru", "Eze", "Falk", "Guerra", "Holm", "Imani", "Jourdan", "Kovac", "Lindqvist", "Mbeki", "Nakano",
         "Ortega", "Pereira", "Qureshi", "Rossi", "Sato", "Tran", "Ulrich", "Vance", "Wolff", "Yilmaz", "Zeman")
DEBUT, INCIDENT, PARTIE = 2145, 2151, 2155  # la simulation, l'Incident, la prise de commandement
MOIS = 30
PAROLE = "Parole"
OUBLI = 60       # en mois : au-delà, un fait n'explique plus une situation


def tirage(*cles):
    return int.from_bytes(sha256("|".join(map(str, cles)).encode()).digest()[:6], "big")


def paire(a, b):
    return "|".join(sorted((a, b)))


def date(mois):
    noms = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")
    return f"{noms[mois % 12]} {DEBUT + mois // 12}"


def nouveau(graine):
    """Le monde de 2155, avec les dix ans d'histoire qui l'ont produit."""
    m = {"graine": str(graine), "mois": 0, "faits": [], "sources": {}, "embargos": {}, "echos": [], "factions": {}}
    for f in LIEU:
        n = tirage(graine, "faction", f)
        m["factions"][f] = {"chef": CHEFS[n % len(CHEFS)], "soutien": 45 + n // 100 % 30, "credit": 50 + n // 10**4 % 30, "reserve": 35 + n // 10**6 % 35}
    noms = list(LIEU)
    m["rancunes"] = {paire(a, b): 20 + tirage(graine, "paire", a, b) % 36 for i, a in enumerate(noms) for b in noms[i + 1:]}  # l'hostilité de fond
    m["hostilite"] = dict(m["rancunes"])
    while m["mois"] < (PARTIE - DEBUT) * 12:
        avancer(m)
        if m["mois"] == (INCIDENT - DEBUT) * 12:  # le seul fait imposé ; son auteur et ses causes ne le sont pas
            auteur = max((f for f in LIEU if f != "Ceinture"), key=lambda f: (m["hostilite"][paire(f, "Ceinture")], tirage(graine, "auteur", f)))
            agir(m, "faux_message", auteur, "Ceinture", [paire(auteur, "Ceinture")], morts=1312, lieu="Pallas")
    return m


def fait(m, i):
    return m["faits"][i]


# --- L'époque : ce que les technologies changent au monde -----------------------------------
def _douce(v, plafond):
    """Un cumul qui grandit toute la partie, ramené à un effet borné."""
    return plafond * v / (abs(v) + 100)


def entrer_dans_l_ere(m, effets):
    """effets : {variable de civilisation: points depuis 2155}, venus de l'arbre des technologies."""
    m["ere"] = {k: round(v, 1) for k, v in effets.items() if v}


def _ere(m, **poids):
    return sum(p * m.get("ere", {}).get(k, 0) for k, p in poids.items())


def cout_de_l_ere(m):
    return 1 + _douce(_ere(m, couts=1), 0.5)


def equilibre(m, cle):
    """Niveau vers lequel tendent réserves, soutien et hostilité, selon l'époque."""
    if "|" in cle:
        separes = "ONU" in cle and ("Mars" in cle or "Ceinture" in cle)
        return min(95, max(5, round(m["rancunes"][cle] + _douce(_ere(m, conflits=2), 25) + _douce(_ere(m, autonomie=2), 20) * separes)))
    if cle == "reserve":
        return round(50 + _douce(_ere(m, prosperite=1, ressources=-2, ecologie=1), 25))
    return round(50 + _douce(_ere(m, sante=2, demographie=1, inegalites=-3, surveillance=-1), 25))


def ajouter(m, type_, f, g=None, causes=(), **plus):
    n = {"id": len(m["faits"]), "mois": m["mois"], "type": type_, "f": f, "g": g, "causes": sorted(set(causes)), **plus}
    m["faits"].append(n)
    return n


def modifier(m, cle, delta, cause=None):
    """cle : « Mars.soutien » ou « Lune|Mars » (hostilité). Une dégradation retient sa cause."""
    if "|" in cle:
        m["hostilite"][cle] = min(100, max(0, m["hostilite"][cle] + delta))
        pire = delta > 0
    else:
        f, champ = cle.split(".")
        m["factions"][f][champ] = min(100, max(0, m["factions"][f][champ] + delta))
        pire = delta < 0
    if pire and cause is not None:
        m["sources"][cle] = cause


def causes_de(m, cles):
    return [i for i in (m["sources"].get(c) for c in cles) if i is not None and m["mois"] - fait(m, i)["mois"] <= OUBLI]


# --- Les règles ----------------------------------------------------------------------
# Effets d'un acte de f envers g. « secret » : la vérité du fait n'est pas publique.
def _effets(f, g):
    h = paire(f, g) if g else None
    return {
        "accident": {f"{f}.reserve": -40},
        "penurie": {f"{f}.soutien": -14, paire(f, BESOINS[f][1]): 14} if f in BESOINS else {},  # on en veut au vendeur
        "refugies": {f"{g}.soutien": -8, h: 10},
        "secours": {f"{g}.reserve": 30, f"{g}.soutien": 6, h: -18},
        "accusation": {f"{f}.soutien": 12, h: 16, f"{g}.credit": -5},
        "embargo": {h: 6},
        "faux_message": {f"{g}.soutien": -16, f"{g}.credit": -12, **({f"{g}.reserve": -15} if g else {})},
        "revelation": {f"{f}.credit": -25, f"{f}.soutien": -14, h: 18},
        "chute": {f"{f}.credit": 10},
        "traite": {h: -35},
    }


def agir(m, type_, f, g=None, cles=(), causes=(), **plus):
    n = ajouter(m, type_, f, g, [*causes_de(m, cles), *causes], **plus)
    if type_ == "faux_message":
        n["secret"] = True
    if type_ == "chute":
        chefs = [c for c in CHEFS if c not in {x["chef"] for x in m["factions"].values()}]
        n["ancien"], m["factions"][f]["chef"] = m["factions"][f]["chef"], chefs[tirage(m["graine"], "chef", n["id"]) % len(chefs)]
        n["nouveau"] = m["factions"][f]["chef"]
        m["factions"][f]["soutien"] = 60
        for autre in LIEU:
            if autre != f:
                modifier(m, paire(f, autre), -8)
    elif type_ == "embargo":
        m["embargos"][g] = n["id"]
        m["sources"][f"{g}.reserve"] = n["id"]
    elif type_ == "traite":
        m["embargos"].pop(g, None)
    for cle, delta in _effets(f, g).get(type_, {}).items():
        if cle and "None" not in cle:
            modifier(m, cle, delta, n["id"])
    return n


def _recent(m, type_, f, mois):
    return any(n["type"] == type_ and n["f"] == f and m["mois"] - n["mois"] < mois for n in reversed(m["faits"]))


def possibles(m, f):
    """[(type, contre, situations qui l'expliquent, faits qui l'expliquent)], du plus pressant au moins pressant."""
    e, p = m["factions"][f], []
    autres = sorted((x for x in LIEU if x != f), key=lambda x: (-m["hostilite"][paire(f, x)], x))
    ennemi, ami = autres[0], autres[-1]
    haine = m["hostilite"][paire(f, ennemi)]
    if e["soutien"] < 20 and not _recent(m, "chute", f, 18):
        p.append(("chute", None, [f"{f}.soutien"], []))
    for n in m["faits"]:
        if n.get("secret") and n["f"] == f and "lieu" not in n and m["mois"] - n["mois"] >= 12 and tirage(m["graine"], "fuite", n["id"], m["mois"]) % 100 < 2:
            p.append(("revelation", n["g"], [], [n["id"]]))
    if e["reserve"] < 25 and not _recent(m, "penurie", f, 18):
        p.append(("penurie", None, [f"{f}.reserve"], []))
    if e["reserve"] < 10 and not _recent(m, "refugies", f, 24):
        p.append(("refugies", ami, [f"{f}.reserve"], []))
    for g, i in m["embargos"].items():
        if f == BESOINS[g][1] and m["mois"] - fait(m, i)["mois"] >= 5 and m["factions"][g]["reserve"] < 30:
            p.append(("traite", g, [f"{g}.reserve"], [i]))
    if haine > 74 and not _recent(m, "faux_message", f, 72):
        p.append(("faux_message", ennemi, [paire(f, ennemi)], []))
    for g, (_, vendeur, _) in BESOINS.items():
        if vendeur == f and g not in m["embargos"] and m["hostilite"][paire(f, g)] > 55 and not _recent(m, "embargo", f, 24):
            p.append(("embargo", g, [paire(f, g)], []))
    if e["soutien"] < 42 and haine > 30 and not _recent(m, "accusation", f, 18):
        p.append(("accusation", ennemi, [f"{f}.soutien", paire(f, ennemi)], []))
    for g in LIEU:
        if g != f and m["factions"][g]["reserve"] < 25 and e["reserve"] > 45 and m["hostilite"][paire(f, g)] < 40 and not _recent(m, "secours", f, 18):
            p.append(("secours", g, [f"{g}.reserve"], []))
    return p


def avancer(m):
    """Un mois. Renvoie les faits nouveaux."""
    m["mois"] += 1
    avant, g0 = len(m["faits"]), m["graine"]
    for f, e in m["factions"].items():
        hasard = tirage(g0, "mois", m["mois"], f)
        vendeur = BESOINS[f][1]
        a_sec = m["factions"][vendeur]["reserve"] < 20  # un vendeur en crise livre mal : la pénurie se propage
        if a_sec and m["sources"].get(f"{vendeur}.reserve") is not None:
            m["sources"][f"{f}.reserve"] = m["sources"][f"{vendeur}.reserve"]
        modifier(m, f"{f}.reserve", (-7 if f in m["embargos"] else (-2 if e["reserve"] > 25 else 1) if a_sec else 2 * (e["reserve"] < equilibre(m, "reserve")) - (e["reserve"] > equilibre(m, "reserve"))) + hasard % 5 - 2)
        modifier(m, f"{f}.soutien", -2 if e["reserve"] < 20 else (e["soutien"] < equilibre(m, "soutien")) - (e["soutien"] > equilibre(m, "soutien")))
        modifier(m, f"{f}.credit", (e["credit"] < 60) - (e["credit"] > 60))
        if hasard // 10 % 1000 < 12:
            agir(m, "accident", f)
        choix = possibles(m, f)
        if choix and hasard // 10**4 % 100 < 45:  # une faction hésite, puis agit
            type_, g, cles, causes = choix[0]
            plus = {"morts": 20 + hasard // 10**6 % 600} if type_ == "faux_message" else {}
            if type_ == "accusation" and hasard // 10**6 % 100 < 60:
                plus["secret"] = True  # elle sait que c'est faux
            agir(m, type_, f, g, cles, causes, **plus)
            if type_ == "revelation":
                fait(m, causes[0])["secret"] = False
                fait(m, causes[0])["su"] = True
    for h, v in m["hostilite"].items():
        modifier(m, h, (v < equilibre(m, h)) - (v > equilibre(m, h)) if m["mois"] % 2 else 0)
    for n in list(m["faits"][:avant]):  # les mensonges du capitaine peuvent aussi se savoir
        if n["type"] == "mensonge" and n["secret"] and m["mois"] - n["mois"] >= 3 and tirage(g0, "parole", n["id"], m["mois"]) % 100 < 6:
            n["secret"] = False
            ajouter(m, "decouvert", PAROLE, n["g"], [n["id"]])
    return m["faits"][avant:]


