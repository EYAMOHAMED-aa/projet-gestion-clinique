"""
MediClinic - Streamlit interface of the clinic management application.
It calls the Flask API (python app.py): start the API first, then run

    streamlit run streamlit_app.py
"""
from collections import Counter
from datetime import date, datetime

import requests
import streamlit as st

import ui

API = "http://127.0.0.1:5000"

st.set_page_config(page_title="MediClinic", page_icon=":material/ecg_heart:", layout="wide")
ui.appliquer_theme()


# ----------------------------------------------------------------------
# API access (the session keeps the Flask login cookie)
# ----------------------------------------------------------------------
def session_http():
    if "http" not in st.session_state:
        st.session_state.http = requests.Session()
    return st.session_state.http


def appel(methode, chemin, **kwargs):
    """Returns (ok, data). Prints nothing: the caller decides."""
    try:
        r = session_http().request(methode, API + chemin, timeout=10, **kwargs)
    except requests.exceptions.ConnectionError:
        return False, {"message": "API unreachable: start it with 'python app.py'."}

    if "application/json" in r.headers.get("Content-Type", ""):
        data = r.json()
    else:
        data = r.content
    return r.ok, data


def resultat(ok, data, succes="Done."):
    if ok:
        st.success(data.get("message", succes) if isinstance(data, dict) else succes)
    else:
        st.error(data.get("message", "Error") if isinstance(data, dict) else "Error")
    return ok


def resultat_puis_rerun(ok, data, succes="Done."):
    """Keeps the success / error message visible after st.rerun()."""
    st.session_state.flash = (ok, data, succes)
    st.rerun()


def afficher_flash():
    if "flash" in st.session_state:
        resultat(*st.session_state.pop("flash"))


def erreur(data):
    st.error(data.get("message", "Error") if isinstance(data, dict) else "Error")


def liste_api(chemin, **kwargs):
    """GET a list; shows the API error and returns [] on failure."""
    ok, data = appel("GET", chemin, **kwargs)
    if not ok:
        erreur(data)
        return []
    return data


# ----------------------------------------------------------------------
# Presentation helpers (read-only)
# ----------------------------------------------------------------------
def nom_complet(p):
    return f"{p.get('prenom', '')} {p.get('nom', '')}".strip()


def annuaire_medecins():
    ok, medecins = appel("GET", "/medecins/")
    return {m["id"]: f"Dr {nom_complet(m)}" for m in medecins} if ok else {}


def annuaire_patients(rdvs):
    noms = {}
    for pid in {r["patient_id"] for r in rdvs}:
        ok, p = appel("GET", f"/patients/{pid}")
        if ok:
            noms[pid] = nom_complet(p)
    return noms


def enrichir(rdvs):
    """Adds readable names next to the IDs returned by the API."""
    if not rdvs:
        return []
    role = st.session_state.role
    medecins = annuaire_medecins() if role != "medecin" else {}
    patients = annuaire_patients(rdvs) if role != "patient" else {}
    return [{**r,
             "patient": patients.get(r["patient_id"], f"Patient #{r['patient_id']}"),
             "medecin": medecins.get(r["medecin_id"], f"Doctor #{r['medecin_id']}"),
             "date": r["date_rdv"], "heure": r["heure_rdv"][:5]} for r in rdvs]


def table_rdv(rdvs, cle):
    """Search + status filter. Only filters what is displayed."""
    if not rdvs:
        ui.vide("No appointments", "Appointments will appear here once booked.")
        return
    role = st.session_state.role
    lignes = enrichir(rdvs)
    c1, c2 = st.columns([2, 1])
    q = c1.text_input("Search", placeholder="Name, reason, date…", key=f"{cle}_q").strip().lower()
    statuts = c2.multiselect("Status", sorted({r["statut"] for r in lignes}), key=f"{cle}_s",
                             placeholder="All statuses")
    visibles = [r for r in lignes
                if (not statuts or r["statut"] in statuts)
                and (not q or q in " ".join(str(v) for v in r.values()).lower())]
    colonnes = {"id": "#", "date": "Date", "heure": "Time"}
    if role != "patient":
        colonnes.update({"patient": "Patient", "patient_id": "Patient ID"})
    if role != "medecin":
        colonnes["medecin"] = "Doctor"
    colonnes.update({"motif": "Reason", "statut": "Status"})
    ui.tableau(visibles, colonnes)


def annuaire_visuel(medecins):
    """Doctor profiles with search, specialty filter and free-slot indicator."""
    if not medecins:
        ui.vide("No doctor yet", "Doctor profiles will appear here.", "doctor")
        return
    ok_s, services = appel("GET", "/admin/services")
    noms_services = {s["id_service"]: s["nom"] for s in services} if ok_s else {}
    c1, c2 = st.columns([2, 1])
    q = c1.text_input("Search a doctor", placeholder="Name or specialty…", key="doc_q").strip().lower()
    specs = sorted({m["specialite"] for m in medecins if m.get("specialite")})
    spec = c2.selectbox("Specialty filter", ["All specialties"] + specs, key="doc_spec")
    cartes = []
    for m in medecins:
        if q and q not in f"{nom_complet(m)} {m.get('specialite') or ''}".lower():
            continue
        if spec != "All specialties" and m.get("specialite") != spec:
            continue
        n = len(creneaux_libres(m["id"]))
        cartes.append((f"Dr {nom_complet(m)}", m.get("specialite") or "General practice",
                       f"{noms_services.get(m.get('service_id'), 'Service —')} · {m.get('telephone') or 'No phone'}",
                       f"{n} free slot{'s' if n != 1 else ''}" if n else "No free slot", n > 0))
    if cartes:
        ui.cartes_medecins(cartes)
    else:
        ui.vide("No match", "Try another name or specialty.", "doctor")


def creneaux_libres(medecin_id):
    """Free and not yet past time slots of a doctor."""
    ok, dispos = appel("GET", f"/medecins/{medecin_id}/disponibilites", params={"libre": "true"})
    if not ok:
        return []
    maintenant = datetime.now().isoformat()
    return [d for d in dispos if f"{d['date']}T{d['heure_debut']}" >= maintenant]


def fiche_patient(patient):
    ui.profil(nom_complet(patient), f"Patient #{patient.get('id', '—')}", [
        ("Age", patient.get("age")), ("Phone", patient.get("telephone")),
        ("Address", patient.get("adresse")), ("Login", patient.get("login")),
        ("Medical history", patient.get("antecedents")),
    ])


def aller_a(page):
    st.session_state.menu = page


# ----------------------------------------------------------------------
# Login / account creation
# ----------------------------------------------------------------------
def page_connexion():
    gauche, droite = st.columns([1, 1.1], gap="large")
    with gauche:
        ui.panneau_connexion()

    with droite:
        ui.entete("Welcome", "Step inside your clinic", "Sign in, or create your patient account.")
        onglet_login, onglet_compte = st.tabs(["Log in", "Create a patient account"])

        with onglet_login:
            login = st.text_input("Login", key="l_login")
            mdp = st.text_input("Password", type="password", key="l_mdp")
            if st.button("Log in", type="primary"):
                with st.spinner("Signing you in…"):
                    ok, data = appel("POST", "/auth/login", json={"login": login, "mot_de_passe": mdp})
                if ok:
                    st.session_state.role = data["role"]
                    st.session_state.user_id = data["id"]
                    ok_me, me = appel("GET", "/auth/me")
                    st.session_state.user = me if ok_me else {}
                    st.rerun()
                else:
                    erreur(data)

        with onglet_compte:
            c1, c2 = st.columns(2)
            nom = c1.text_input("Last name")
            prenom = c2.text_input("First name")
            tel = c1.text_input("Phone")
            age = c2.number_input("Age", min_value=0, max_value=120, value=0)
            adresse = st.text_input("Address")
            antecedents = st.text_area("Medical history")
            c3, c4 = st.columns(2)
            login_n = c3.text_input("Login", key="r_login")
            mdp_n = c4.text_input("Password (8 characters min.)", type="password", key="r_mdp")
            if st.button("Create account", type="primary"):
                resultat(*appel("POST", "/auth/register", json={
                    "nom": nom, "prenom": prenom, "telephone": tel, "age": age or None,
                    "adresse": adresse, "antecedents": antecedents,
                    "login": login_n, "mot_de_passe": mdp_n,
                }))


# ----------------------------------------------------------------------
# Dashboard (read-only overview built from the existing GET endpoints)
# ----------------------------------------------------------------------
def page_tableau_de_bord():
    role = st.session_state.role
    user = st.session_state.get("user", {})
    maintenant = datetime.now()
    aujourdhui = date.today().isoformat()
    moment = "Good morning" if maintenant.hour < 12 else "Good afternoon" if maintenant.hour < 18 else "Good evening"
    qui = f"Dr. {user.get('nom', '')}" if role == "medecin" else user.get("prenom", "")
    messages = {
        "admin": "Your clinic, connected and running smoothly.",
        "sousadmin": "Your service at a glance.",
        "medecin": "Your day, your patients, in one place.",
        "patient": "Your health journey, clearly organised.",
    }
    ui.accueil(maintenant.strftime("%A, %d %B %Y"), f"{moment}, {qui}.", messages[role])

    rdvs = liste_api("/rendezvous/")
    actifs = [r for r in rdvs if r["statut"] in ("Pending", "Confirmed")]
    du_jour = [r for r in rdvs if r["date_rdv"] == aujourdhui and r["statut"] != "Cancelled"]
    attente = [r for r in rdvs if r["statut"] == "Pending"]
    a_venir = [r for r in actifs if f"{r['date_rdv']}T{r['heure_rdv']}" >= maintenant.isoformat()]
    patients = []

    if role in ("admin", "sousadmin"):
        patients = liste_api("/patients/")
        medecins = liste_api("/medecins/")
        libres = sum(1 for m in medecins if creneaux_libres(m["id"]))
        ui.statistiques([
            ("users", len(patients), "Total patients", "In your service" if role == "sousadmin" else "Registered accounts"),
            ("calendar", len(du_jour), "Today's appointments", "Cancelled ones excluded"),
            ("doctor", libres, "Available doctors", f"With a free slot, out of {len(medecins)}"),
            ("clock", len(attente), "Pending appointments", "Awaiting confirmation"),
        ])
    elif role == "medecin":
        libres = creneaux_libres(st.session_state.user_id)
        ui.statistiques([
            ("calendar", len(du_jour), "Today's appointments", "Cancelled ones excluded"),
            ("clock", len(attente), "Pending appointments", "Awaiting your confirmation"),
            ("users", len({r["patient_id"] for r in rdvs}), "Your patients", "With an appointment"),
            ("check", len(libres), "Free time slots", "Upcoming availability"),
        ])
    else:
        ui.statistiques([
            ("calendar", len(a_venir), "Upcoming appointments", "Pending or confirmed"),
            ("clock", len(attente), "Pending appointments", "Awaiting confirmation"),
            ("check", sum(r["statut"] == "Completed" for r in rdvs), "Completed visits", "All time"),
            ("doctor", len(annuaire_medecins()), "Doctors", "In the clinic"),
        ])

    gauche, droite = st.columns([1.7, 1], gap="large")
    with gauche:
        if role == "patient":
            ui.section("Your next appointments")
            selection, cle = a_venir[:6], "medecin"
        else:
            ui.section("Today's appointments")
            selection, cle = du_jour, "patient"
        if selection:
            ui.liste([(r[cle], f"{r['date']} · {r['heure']} · {r.get('motif') or 'No reason given'}", r["statut"])
                      for r in enrichir(selection)])
        else:
            ui.vide("A clear schedule", "No appointment to show here.")

        if role in ("admin", "sousadmin"):
            ui.section("Latest patient accounts")
            recents = sorted(patients, key=lambda p: p["id"], reverse=True)[:5]
            if recents:
                ui.liste([(nom_complet(p), f"Patient #{p['id']} · {p.get('telephone') or 'No phone'}", None)
                          for p in recents])
            else:
                ui.vide("No patient yet", "New patient accounts will appear here.", "users")

    with droite:
        ui.section("Quick actions")
        for page in [p for p in MENUS[role] if p != "Dashboard"]:
            st.button(f"{ICONES[page]}  {page}", key=f"quick_{page}", on_click=aller_a, args=(page,))

        ui.section("Notifications")
        if role == "patient":
            confirmes = sum(r["statut"] == "Confirmed" for r in a_venir)
            note = f"{confirmes} upcoming appointment(s) confirmed." if confirmes else None
        else:
            note = f"{len(attente)} appointment(s) awaiting confirmation." if attente else None
        if note:
            ui.notification(note)
        else:
            st.caption("You're all caught up.")

        ui.section("Appointment activity")
        if rdvs:
            comptes = Counter(r["statut"] for r in rdvs)
            ui.repartition({s: comptes[s] for s in ui.STATUTS if comptes[s]})
        else:
            st.caption("No activity yet.")


# ----------------------------------------------------------------------
# Patient
# ----------------------------------------------------------------------
def page_patient(menu):
    uid = st.session_state.user_id

    if menu == "Book an appointment":
        ok, medecins = appel("GET", "/medecins/")
        if not ok or not medecins:
            ui.vide("No doctor available.", "Please check back later.", "doctor")
            return
        gauche, droite = st.columns([1.4, 1], gap="large")
        with gauche, st.container(key="card_booking"):
            choix = {f"Dr {m['prenom']} {m['nom']} ({m.get('specialite') or '—'})": m["id"] for m in medecins}
            nom_m = st.selectbox("Doctor", list(choix))
            ok, dispos = appel("GET", f"/medecins/{choix[nom_m]}/disponibilites", params={"libre": "true"})
            if not ok or not dispos:
                ui.vide("This doctor has no free time slot.", "Choose another doctor.")
                dispos = []
            else:
                creneaux = {f"{d['date']} from {d['heure_debut']} to {d['heure_fin']}": d["id_dispo"] for d in dispos}
                creneau = st.selectbox("Time slot", list(creneaux))
                motif = st.text_input("Reason for visit")
                if st.button("Book", type="primary"):
                    resultat(*appel("POST", "/rendezvous/", json={
                        "disponibilite_id": creneaux[creneau], "medecin_id": choix[nom_m], "motif": motif}),
                        succes="Appointment booked.")
        with droite:
            m = next(m for m in medecins if m["id"] == choix[nom_m])
            ui.profil(f"Dr {nom_complet(m)}", m.get("specialite") or "General practice",
                      [("Phone", m.get("telephone")), ("Free slots", len(creneaux_libres(m["id"])))])

    elif menu == "My appointments":
        ok, rdvs = appel("GET", "/rendezvous/")
        if not ok:
            erreur(rdvs)
            return
        table_rdv(rdvs, "pat")
        actifs = {f"#{r['id']} – {r['date_rdv']} {r['heure_rdv']} ({r['statut']})": r["id"]
                  for r in rdvs if r["statut"] != "Cancelled"}
        if actifs:
            ui.section("Cancel an appointment")
            with st.container(key="card_cancel"):
                choix = st.selectbox("Appointment to cancel", list(actifs))
                if st.button("Cancel this appointment"):
                    resultat_puis_rerun(*appel("DELETE", f"/rendezvous/{actifs[choix]}"),
                                        succes="Appointment cancelled.")

    elif menu == "My medical history":
        ok, data = appel("GET", f"/patients/{uid}/historique")
        if not ok:
            erreur(data)
            return
        ui.section("My information")
        fiche_patient(data.get("patient", {}))
        dossier = data.get("dossier")
        if dossier:
            ui.section("Observations")
            st.caption(f"Last visit: {dossier.get('date_derniere_visite') or '—'}")
            ui.chronologie(dossier.get("observations", []))


# ----------------------------------------------------------------------
# Doctor
# ----------------------------------------------------------------------
def page_medecin(menu):
    uid = st.session_state.user_id

    if menu == "My appointments":
        ok, rdvs = appel("GET", "/rendezvous/")
        if not ok:
            erreur(rdvs)
            return
        table_rdv(rdvs, "med")
        if rdvs:
            ui.section("Update an appointment")
            with st.container(key="card_status"):
                choix = {f"#{r['id']} – {r['date_rdv']} {r['heure_rdv']} ({r['statut']})": r["id"] for r in rdvs}
                sel = st.selectbox("Appointment", list(choix))
                nouveau = st.radio("New status", ["Confirmed", "Completed"], horizontal=True)
                if st.button("Update status", type="primary"):
                    resultat_puis_rerun(*appel("PUT", f"/rendezvous/{choix[sel]}/statut", json={"statut": nouveau}))

    elif menu == "My calendar":
        ok, dispos = appel("GET", f"/medecins/{uid}/disponibilites")
        if not ok:
            erreur(dispos)
            dispos = []
        ui.tableau([{**d, "etat": "Free" if d["est_libre"] else "Booked"} for d in dispos],
                   {"id_dispo": "#", "date": "Date", "heure_debut": "Start", "heure_fin": "End", "etat": "Availability"})
        ui.section("Add a time slot")
        with st.container(key="card_slot"):
            c1, c2, c3 = st.columns(3)
            jour = c1.date_input("Date")
            debut = c2.time_input("Start")
            fin = c3.time_input("End")
            if st.button("Add", type="primary"):
                resultat_puis_rerun(*appel("POST", "/medecins/moi/disponibilites", json={
                    "date": jour.isoformat(), "heure_debut": debut.strftime("%H:%M:%S"),
                    "heure_fin": fin.strftime("%H:%M:%S")}), succes="Time slot added.")
        if dispos:
            ui.section("Remove a time slot")
            with st.container(key="card_slot_del"):
                choix = {f"#{d['id_dispo']} – {d['date']} {d['heure_debut']}": d["id_dispo"] for d in dispos}
                sel = st.selectbox("Time slot to delete", list(choix))
                if st.button("Delete time slot"):
                    resultat_puis_rerun(*appel("DELETE", f"/medecins/moi/disponibilites/{choix[sel]}"),
                                        succes="Deleted.")

    elif menu == "Medical records":
        with st.container(key="card_record"):
            patient_id = st.number_input("Patient ID", min_value=1, step=1)
            if st.button("Show record", type="primary"):
                st.session_state.dossier_patient = int(patient_id)
        pid = st.session_state.get("dossier_patient")
        if not pid:
            ui.vide("Open a medical record", "Enter a patient ID to begin.", "file")
            return
        ok, dossier = appel("GET", f"/dossiers/{pid}")
        if not ok:
            erreur(dossier)
            return
        ok_p, patient = appel("GET", f"/patients/{pid}")
        if ok_p:
            fiche_patient(patient)
        gauche, droite = st.columns([1.3, 1], gap="large")
        with gauche:
            ui.section("Consultation notes")
            st.caption(f"Last visit: {dossier.get('date_derniere_visite') or '—'}")
            ui.chronologie(dossier.get("observations", []))
        with droite:
            ui.section("Add an observation / treatment")
            with st.container(key="card_obs"):
                obs = st.text_area("Observations")
                trait = st.text_area("Treatment")
                if st.button("Save observation", type="primary"):
                    resultat_puis_rerun(*appel("POST", f"/dossiers/{pid}/observations",
                                               json={"observations": obs, "traitement": trait}),
                                        succes="Observation added.")

    elif menu == "Patient history":
        with st.container(key="card_history"):
            patient_id = st.number_input("Patient ID", min_value=1, step=1, key="h_pid")
            demande = st.button("Show history", type="primary")
        if demande:
            ok, data = appel("GET", f"/patients/{int(patient_id)}/historique")
            if ok:
                fiche_patient(data.get("patient", {}))
                if data.get("dossier"):
                    ui.section("Observations")
                    ui.chronologie(data["dossier"].get("observations", []))
            else:
                erreur(data)


# ----------------------------------------------------------------------
# General admin / sub-admin
# ----------------------------------------------------------------------
def telecharger_rapport(chemin, params, etiquette):
    c1, c2 = st.columns(2)
    for colonne, fmt, mime in (
        (c1, "pdf", "application/pdf"),
        (c2, "xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ):
        ok, contenu = appel("GET", chemin, params={**params, "format": fmt})
        if ok and isinstance(contenu, bytes):
            colonne.download_button(f"Export {fmt.upper()}", contenu, icon=":material/download:",
                                    file_name=f"{etiquette}.{fmt}", mime=mime)
        else:
            colonne.warning(contenu.get("message", "Export failed") if isinstance(contenu, dict) else "Export failed")


def afficher_rapport(data):
    ui.section(data.get("portee", "Report"))
    st.caption(f"Report #{data.get('id_rapport')} · generated on "
               f"{str(data.get('date_generation', ''))[:16].replace('T', ' at ')}")
    ui.statistiques([
        ("users", data.get("nb_patients"), "Patients", "In this scope"),
        ("doctor", data.get("nb_medecins"), "Doctors", "In this scope"),
        ("calendar", data.get("nb_rdv"), "Appointments", "All statuses"),
    ])
    ui.profil("Specialties requested", "Based on appointments",
              [("Specialties", data.get("specialites_sollicitees"))])


def page_admin(menu):
    role = st.session_state.role

    if menu == "Services":
        ok, services = appel("GET", "/admin/services")
        if not ok:
            erreur(services)
            services = []
        ui.tableau(services, {"id_service": "#", "nom": "Service", "nb_medecins": "Doctors",
                              "sous_admin_id": "Sub-admin ID"})
        if role == "admin":
            c1, c2 = st.columns(2, gap="large")
            with c1:
                ui.section("New service")
                with st.container(key="card_service"):
                    nom = st.text_input("New service name")
                    if st.button("Create service", type="primary"):
                        resultat_puis_rerun(*appel("POST", "/admin/services", json={"nom": nom}),
                                            succes="Service created.")
            if services:
                with c2:
                    ui.section("Remove a service")
                    with st.container(key="card_service_del"):
                        choix = {s["nom"]: s["id_service"] for s in services}
                        sel = st.selectbox("Service to delete", list(choix))
                        if st.button("Delete service"):
                            resultat_puis_rerun(*appel("DELETE", f"/admin/services/{choix[sel]}"), succes="Deleted.")

    elif menu == "Sub-admins":
        ok, subs = appel("GET", "/admin/sous-admins")
        if not ok:
            erreur(subs)
            subs = []
        ok_s, services = appel("GET", "/admin/services")
        noms_s = {s["id_service"]: s["nom"] for s in services} if ok_s else {}
        ui.tableau([{**s, "service": noms_s.get(s.get("service_id"), "—")} for s in subs],
                   {"id": "#", "prenom": "First name", "nom": "Last name", "login": "Login",
                    "telephone": "Phone", "service": "Service"})
        ui.section("Add a sub-admin (head of service)")
        if not ok_s or not services:
            ui.vide("Create a service first.", "A sub-admin always manages one service.", "grid")
            return
        with st.container(key="card_sub"):
            c1, c2 = st.columns(2)
            nom = c1.text_input("Last name", key="sa_nom")
            prenom = c2.text_input("First name", key="sa_prenom")
            login = c1.text_input("Login", key="sa_login")
            mdp = c2.text_input("Password", type="password", key="sa_mdp")
            choix_s = {s["nom"]: s["id_service"] for s in services}
            service = st.selectbox("Service managed", list(choix_s))
            if st.button("Create sub-admin", type="primary"):
                resultat_puis_rerun(*appel("POST", "/admin/sous-admins", json={
                    "nom": nom, "prenom": prenom, "login": login, "mot_de_passe": mdp,
                    "service_id": choix_s[service]}), succes="Sub-admin created.")
        if subs:
            ui.section("Remove a sub-admin")
            with st.container(key="card_sub_del"):
                choix = {f"{s['prenom']} {s['nom']} (#{s['id']})": s["id"] for s in subs}
                sel = st.selectbox("Sub-admin to delete", list(choix))
                if st.button("Delete sub-admin"):
                    resultat_puis_rerun(*appel("DELETE", f"/admin/sous-admins/{choix[sel]}"), succes="Deleted.")

    elif menu == "Doctors":
        ok, medecins = appel("GET", "/medecins/")
        if not ok:
            erreur(medecins)
            medecins = []
        onglet_profils, onglet_table, onglet_ajout = st.tabs(["Profiles", "Table", "Add a doctor"])
        with onglet_profils:
            annuaire_visuel(medecins)
        with onglet_table:
            ui.tableau(medecins, {"id": "#", "prenom": "First name", "nom": "Last name", "specialite": "Specialty",
                                  "telephone": "Phone", "login": "Login", "service_id": "Service ID"})
        with onglet_ajout, st.container(key="card_doctor"):
            c1, c2 = st.columns(2)
            nom = c1.text_input("Last name", key="m_nom")
            prenom = c2.text_input("First name", key="m_prenom")
            spec = c1.text_input("Specialty")
            tel = c2.text_input("Phone", key="m_tel")
            login = c1.text_input("Login", key="m_login")
            mdp = c2.text_input("Password", type="password", key="m_mdp")
            service_id = None
            if role == "admin":
                ok_s, services = appel("GET", "/admin/services")
                if ok_s and services:
                    choix_s = {s["nom"]: s["id_service"] for s in services}
                    service_id = choix_s[st.selectbox("Service", list(choix_s))]
            if st.button("Create doctor", type="primary"):
                resultat_puis_rerun(*appel("POST", "/medecins/", json={
                    "nom": nom, "prenom": prenom, "specialite": spec, "telephone": tel,
                    "login": login, "mot_de_passe": mdp, "service_id": service_id}),
                    succes="Doctor created.")
        if medecins:
            with st.expander("Remove a doctor", icon=":material/person_remove:"):
                choix = {f"Dr {m['prenom']} {m['nom']} (#{m['id']})": m["id"] for m in medecins}
                sel = st.selectbox("Doctor to delete", list(choix))
                if st.button("Delete doctor"):
                    resultat_puis_rerun(*appel("DELETE", f"/medecins/{choix[sel]}"), succes="Deleted.")

    elif menu == "Service appointments":
        ok, rdvs = appel("GET", "/rendezvous/")
        if not ok:
            erreur(rdvs)
            return
        table_rdv(rdvs, "adm")

    elif menu == "Service report":
        params = {}
        if role == "admin":
            ok_s, services = appel("GET", "/admin/services")
            if not ok_s or not services:
                ui.vide("No service.", "Create a service to generate its report.", "grid")
                return
            choix_s = {s["nom"]: s["id_service"] for s in services}
            params["service_id"] = choix_s[st.selectbox("Service", list(choix_s))]
        if st.button("Generate report", type="primary"):
            with st.spinner("Preparing your report…"):
                st.session_state.rapport_service = appel("GET", "/admin/rapports/service", params=params)
        rapport = st.session_state.get("rapport_service")
        if rapport:
            ok, data = rapport
            if ok:
                afficher_rapport(data)
                telecharger_rapport("/admin/rapports/service", params, "rapport_service")
            else:
                erreur(data)
        else:
            ui.vide("No report generated yet", "Generate one to see the figures and export them.", "file")

    elif menu == "Global report":
        if st.button("Generate global report", type="primary"):
            with st.spinner("Preparing your report…"):
                st.session_state.rapport_global = appel("GET", "/admin/rapports/global")
        rapport = st.session_state.get("rapport_global")
        if rapport:
            ok, data = rapport
            if ok:
                afficher_rapport(data)
                telecharger_rapport("/admin/rapports/global", {}, "rapport_global")
            else:
                erreur(data)
        else:
            ui.vide("No report generated yet", "Generate one to see the figures and export them.", "file")


# ----------------------------------------------------------------------
# Main application
# ----------------------------------------------------------------------
MENUS = {
    "patient": ["Dashboard", "Book an appointment", "My appointments", "My medical history"],
    "medecin": ["Dashboard", "My appointments", "My calendar", "Medical records", "Patient history"],
    "sousadmin": ["Dashboard", "Doctors", "Service appointments", "Service report"],
    "admin": ["Dashboard", "Services", "Sub-admins", "Doctors", "Global report", "Service report"],
}
PAGES = {"patient": page_patient, "medecin": page_medecin,
         "sousadmin": page_admin, "admin": page_admin}
ROLES = {"patient": "Patient", "medecin": "Doctor", "sousadmin": "Head of service", "admin": "General admin"}
ICONES = {
    "Dashboard": ":material/space_dashboard:",
    "Book an appointment": ":material/event_available:",
    "My appointments": ":material/calendar_month:",
    "My medical history": ":material/clinical_notes:",
    "My calendar": ":material/schedule:",
    "Medical records": ":material/folder_shared:",
    "Patient history": ":material/history:",
    "Services": ":material/local_hospital:",
    "Sub-admins": ":material/manage_accounts:",
    "Doctors": ":material/stethoscope:",
    "Service appointments": ":material/calendar_month:",
    "Service report": ":material/analytics:",
    "Global report": ":material/monitoring:",
}
DESCRIPTIONS = {
    "Book an appointment": "Choose a doctor, pick a free time slot and tell us why you're coming.",
    "My appointments": "Follow every appointment and its status.",
    "My medical history": "Your information and consultation notes.",
    "My calendar": "Manage the time slots patients can book.",
    "Medical records": "Consult a record and add observations and treatments.",
    "Patient history": "Review a patient's medical background.",
    "Services": "The departments of your clinic.",
    "Sub-admins": "The heads of service.",
    "Doctors": "Profiles, specialties and availability.",
    "Service appointments": "Appointments booked with the doctors of your service.",
    "Service report": "Figures for one service, exportable to PDF and Excel.",
    "Global report": "Figures for the whole clinic, exportable to PDF and Excel.",
}


def main():
    if "role" not in st.session_state:
        page_connexion()
        return

    role = st.session_state.role
    user = st.session_state.get("user", {})

    with st.sidebar:
        ui.barre_laterale(nom_complet(user), ROLES[role])
        menu = st.radio("Menu", MENUS[role], key="menu", label_visibility="collapsed",
                        format_func=lambda p: f"{ICONES[p]}  {p}")
        with st.container(key="logout"):
            if st.button("Log out", icon=":material/logout:"):
                appel("POST", "/auth/logout")
                st.session_state.clear()
                st.rerun()

    afficher_flash()
    if menu == "Dashboard":
        page_tableau_de_bord()
    else:
        ui.entete(ROLES[role], menu, DESCRIPTIONS[menu])
        PAGES[role](menu)


main()