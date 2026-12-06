"""
MediClinic - Streamlit interface of the clinic management application.
It calls the Flask API (python app.py): start the API first, then run

    streamlit run streamlit_app.py
"""
import base64
import calendar
from collections import Counter
from datetime import date, datetime, time as dtime, timedelta

import requests
import streamlit as st

import ui

API = "http://127.0.0.1:5000"

st.set_page_config(page_title="MediClinic", page_icon=":material/ecg_heart:", layout="wide")
ui.appliquer_theme(st.session_state.get("role"))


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
             "date": r["date_rdv"], "heure": r["heure_rdv"][:5],
             "priorite": "Urgent" if r.get("urgent") else "Normal"} for r in rdvs]


def table_rdv(rdvs, cle):
    """Search + status filter. Only filters what is displayed."""
    if not rdvs:
        ui.vide("No appointments", "Appointments will appear here once booked.")
        return
    role = st.session_state.role
    lignes = enrichir(rdvs)
    c1, c2 = st.columns([2, 1])
    q = c1.text_input("Search", placeholder="Name, reason, date…", key=f"{cle}_q").strip().lower()
    statuts = c2.multiselect("Status", list(ui.STATUTS), key=f"{cle}_s", placeholder="All statuses")
    visibles = [r for r in lignes
                if (not statuts or r["statut"] in statuts)
                and (not q or q in " ".join(str(v) for v in r.values()).lower())]
    colonnes = {"id": "#", "date": "Date", "heure": "Time"}
    if role != "patient":
        colonnes.update({"patient": "Patient", "patient_id": "Patient ID"})
    if role != "medecin":
        colonnes["medecin"] = "Doctor"
    colonnes.update({"motif": "Reason", "priorite": "Priority", "statut": "Status"})
    ui.tableau(visibles, colonnes)


def creneaux_libres(medecin_id):
    """Free START times of a doctor: [{"date", "debut", "fin"}], i.e. start between debut and fin."""
    ok, plages = appel("GET", f"/medecins/{medecin_id}/creneaux-libres")
    return plages if ok else []


def fiche_patient(patient):
    ui.profil(nom_complet(patient), f"Patient #{patient.get('id', '—')}", [
        ("Age", patient.get("age")), ("Phone", patient.get("telephone")),
        ("Address", patient.get("adresse")), ("Login", patient.get("login")),
        ("Medical history", patient.get("antecedents")),
    ])


# ----------------------------------------------------------------------
# Login / account creation
# ----------------------------------------------------------------------
def page_connexion():
    with st.container(key="login_wrap"):
        gauche, droite = st.columns([1, 1.1], gap="small")
    with gauche:
        ui.panneau_connexion()

    with droite, st.container(key="card_login"):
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


@st.fragment(run_every="15s")
def banniere(salutation, message):
    """Welcome banner with the current date and time, refreshed on its own."""
    maintenant = datetime.now()
    ui.accueil(maintenant.strftime("%A, %d %B %Y"), maintenant.strftime("%H:%M"), salutation, message)


# ----------------------------------------------------------------------
# Dashboard (read-only overview built from the existing GET endpoints)
# ----------------------------------------------------------------------
def page_tableau_de_bord():
    role = st.session_state.role
    user = st.session_state.get("user", {})
    maintenant = datetime.now()
    aujourdhui = date.today().isoformat()
    moment = "Good morning" if maintenant.hour < 12 else "Good afternoon" if maintenant.hour < 18 else "Good evening"
    qui = {"admin": "Admin", "medecin": f"Dr. {user.get('nom', '')}"}.get(role, user.get("prenom", ""))
    messages = {
        "admin": "Your clinic, connected and running smoothly.",
        "sousadmin": "Your service at a glance.",
        "medecin": "Your day, your patients, in one place.",
        "patient": "Your health journey, clearly organised.",
    }
    banniere(f"{moment}, {qui}.", messages[role])

    rdvs = liste_api("/rendezvous/")
    actifs = [r for r in rdvs if r["statut"] in ("Pending", "Confirmed")]
    du_jour = [r for r in rdvs if r["date_rdv"] == aujourdhui and r["statut"] != "Cancelled"]
    attente = [r for r in rdvs if r["statut"] == "Pending"]
    a_venir = [r for r in actifs if f"{r['date_rdv']}T{r['heure_rdv']}" >= maintenant.isoformat()]
    patients = []

    if role in ("admin", "sousadmin"):
        patients = liste_api("/patients/")
        medecins = liste_api("/medecins/")
        libres = len(liste_api("/medecins/", params={"disponible": "true"}))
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
            ui.liste([(r[cle], f"{r['date']} · {r['heure']} · {r.get('motif') or 'No reason given'}", r["statut"],
                       r.get("urgent")) for r in enrichir(selection)])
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
def reservation():
    """Select a service -> choose a doctor -> date and any time inside the doctor's free window."""
    ok, medecins = appel("GET", "/medecins/", params={"disponible": "true"})
    if not ok:
        erreur(medecins)
        return
    if not medecins:
        ui.vide("No doctor available.", "No doctor has free time right now. Please check back later.", "doctor")
        return
    ok_s, services = appel("GET", "/admin/services")
    noms_services = {s["id_service"]: s["nom"] for s in services} if ok_s else {}

    def nom_service(i):  # always a name, never an ID
        return noms_services.get(i) or "General"

    def id_service(m):
        return m.get("service_id") or 0

    ids = sorted({id_service(m) for m in medecins}, key=lambda i: nom_service(i).lower())
    medecin = None
    gauche, droite = st.columns([1.4, 1], gap="large")
    with gauche, st.container(key="card_booking"):
        service_id = st.selectbox("Service", ids, index=None, placeholder="Select a service",
                                  format_func=nom_service, key="bk_service")
        if service_id is None:
            st.caption("Select a service to see its doctors.")
        else:
            du_service = [m for m in medecins if id_service(m) == service_id]
            medecin = st.selectbox("Doctor", du_service, index=None, placeholder="Choose your doctor",
                                   key=f"bk_doc_{service_id}", format_func=lambda m: (
                                       f"Dr {nom_complet(m)} · {m.get('specialite') or 'General practice'}"))
        if medecin is not None:
            plages = creneaux_libres(medecin["id"])
            if not plages:
                ui.vide("No free time", "This doctor has no free time left. Choose another doctor.")
            else:
                premier = date.fromisoformat(plages[0]["date"])
                c1, c2 = st.columns(2)
                jour = c1.date_input("Date", premier, min_value=date.today(), key=f"bk_date_{medecin['id']}")
                du_jour = [p for p in plages if p["date"] == jour.isoformat()]
                defaut = datetime.strptime(du_jour[0]["debut"], "%H:%M").time() if du_jour else dtime(9, 0)
                heure = c2.time_input("Time (type any time)", defaut, step=60,
                                      key=f"bk_time_{medecin['id']}_{jour}")

                if du_jour:
                    st.caption("Each appointment lasts 30 minutes. You can start it at any time between:")
                    ui.creneaux([f"{p['debut']} and {p['fin']}" for p in du_jour])
                else:
                    suivants = sorted({p["date"] for p in plages if p["date"] > jour.isoformat()})[:4]
                    st.caption("No free time on this date."
                               + (f" Next available: {', '.join(suivants)}." if suivants else ""))

                h = heure.strftime("%H:%M")
                valide = any(p["debut"] <= h <= p["fin"] for p in du_jour)
                if valide:
                    fin = (datetime.combine(jour, heure) + timedelta(minutes=30)).strftime("%H:%M")
                    st.success(f"Available: your appointment would run from {h} to {fin}.")
                elif du_jour:
                    st.warning(f"{h} is not free. Pick a time between "
                               + " or ".join(f"{p['debut']} and {p['fin']}" for p in du_jour) + ".")

                n = st.session_state.get("bk_n", 0)
                urgence = st.radio("Priority", ["Normal", "Urgent"], horizontal=True, key=f"bk_prio_{n}")
                motif = st.text_input("Reason for visit (required)", key=f"bk_motif_{n}",
                                      placeholder="Describe briefly why you need this appointment")
                if st.button("Book", type="primary"):
                    if not motif.strip():
                        st.error("The reason for the visit is required.")
                    elif not valide:
                        st.error("Choose a time inside the doctor's free time.")
                    else:
                        ok_r, data = appel("POST", "/rendezvous/", json={
                            "medecin_id": medecin["id"], "date": jour.isoformat(), "heure": h,
                            "motif": motif.strip(), "urgent": urgence == "Urgent"})
                        if ok_r:
                            st.session_state.bk_n = n + 1
                            resultat_puis_rerun(ok_r, data, "Appointment booked.")
                        else:
                            erreur(data)
    with droite:
        if medecin is not None:
            ui.profil(f"Dr {nom_complet(medecin)}", medecin.get("specialite") or "General practice",
                      [("Service", nom_service(id_service(medecin))), ("Phone", medecin.get("telephone"))])


def page_patient(menu):
    uid = st.session_state.user_id

    if menu == "Book an appointment":
        reservation()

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
        dossier = data.get("dossier") or {}
        st.caption(f"Last visit: {dossier.get('date_derniere_visite') or '—'}")
        ui.section("Consultation reports")
        ui.rapports(dossier.get("rapports", []))
        if dossier.get("observations"):
            ui.section("Observations")
            ui.chronologie(dossier["observations"])


# ----------------------------------------------------------------------
# Doctor
# ----------------------------------------------------------------------
def choisir_jour(jour):
    st.session_state.cal_jour = jour


def changer_mois(delta):
    if delta == 0:
        st.session_state.cal_mois = date.today().replace(day=1)
        choisir_jour(date.today())
        return
    m = st.session_state.cal_mois
    index = m.year * 12 + m.month - 1 + delta
    st.session_state.cal_mois = date(index // 12, index % 12 + 1, 1)


def calendrier(libres, rdvs):
    """Monthly view: one coloured circle per day (grey free, blue appointment, red urgent)."""
    st.session_state.setdefault("cal_mois", date.today().replace(day=1))
    st.session_state.setdefault("cal_jour", date.today())
    mois, choisi = st.session_state.cal_mois, st.session_state.cal_jour

    evenements = {}
    for p in libres:
        evenements.setdefault(p["date"], Counter())["Free"] += 1
    for r in rdvs:
        if r["statut"] != "Cancelled":
            evenements.setdefault(r["date_rdv"], Counter())["Urgent" if r.get("urgent") else "Normal"] += 1

    gauche, droite = st.columns([1, 1.15], gap="large")
    with gauche, st.container(key="card_calendar"):
        with st.container(key="calnav"):
            c1, c2, c3, c4 = st.columns([3, 1, 1.6, 1], vertical_alignment="center")
        c1.markdown(f"##### {mois.strftime('%B %Y')}")
        c2.button("‹", key="cal_prev", on_click=changer_mois, args=(-1,))
        c3.button("Today", key="cal_today", on_click=changer_mois, args=(0,))
        c4.button("›", key="cal_next", on_click=changer_mois, args=(1,))

        styles = []
        with st.container(key="calgrid"):
            for col, nom in zip(st.columns(7), ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")):
                col.markdown(f'<div class="mc-dow">{nom}</div>', unsafe_allow_html=True)
            for semaine in calendar.Calendar().monthdatescalendar(mois.year, mois.month):
                for col, jour in zip(st.columns(7), semaine):
                    if jour.month != mois.month:
                        col.markdown('<div class="mc-noday"></div>', unsafe_allow_html=True)
                        continue
                    cle = f"day_{jour.isoformat()}"
                    col.button(str(jour.day), key=cle, on_click=choisir_jour, args=(jour,))
                    styles.append(ui.style_jour(cle, evenements.get(jour.isoformat()),
                                                jour == date.today(), jour == choisi, jour < date.today()))
        ui.styles(styles)
        ui.legende()

    with droite:
        ui.section(choisi.strftime("%A, %d %B"))
        iso = choisi.isoformat()
        du_jour = enrichir([r for r in rdvs if r["date_rdv"] == iso and r["statut"] != "Cancelled"])
        reste = [p for p in libres if p["date"] == iso]
        if du_jour:
            ui.liste([(r["patient"], f"{r['heure']} · {r.get('motif') or 'No reason given'}", r["statut"],
                       r.get("urgent")) for r in du_jour])
        if reste:
            st.caption("Still bookable: patients can start an appointment between")
            ui.creneaux([f"{p['debut']} and {p['fin']}" for p in reste])
        if not du_jour and not reste:
            ui.vide("Nothing planned", "Use “Add availability” below.")


@st.dialog("Add availability")
def dialogue_creneau(dispos):
    """A window (e.g. 19:00 to 23:00): patients book 30-minute appointments inside it."""
    jour0 = max(st.session_state.get("cal_jour", date.today()), date.today())
    c1, c2, c3 = st.columns(3)
    jour = c1.date_input("Date", jour0, min_value=date.today())
    debut = c2.time_input("From", dtime(9, 0), step=300)
    fin = c3.time_input("Until", dtime(12, 0), step=300)
    st.caption("Patients can book appointments of 30 minutes anywhere inside this window.")
    if st.button("Add", type="primary"):
        if fin <= debut:
            st.error("The end time must be after the start time.")
        elif datetime.combine(jour, fin) <= datetime.now():
            st.error("This window is already over.")
        else:
            h1, h2 = debut.strftime("%H:%M:%S"), fin.strftime("%H:%M:%S")
            conflit = next((d for d in dispos if d["date"] == jour.isoformat()
                            and d["heure_debut"] < h2 and h1 < d["heure_fin"]), None)
            if conflit:
                st.error(f"This overlaps an existing window ({conflit['heure_debut'][:5]} – "
                         f"{conflit['heure_fin'][:5]}).")
            else:
                envoyer("POST", "/medecins/moi/disponibilites", "Availability added.",
                        {"date": jour.isoformat(), "heure_debut": h1, "heure_fin": h2})


# ----------------------------------------------------------------------
# Doctor: appointment table, consultation report
# ----------------------------------------------------------------------
def confirmer_rdv(rdv_id):
    resultat_puis_rerun(*appel("PUT", f"/rendezvous/{rdv_id}/statut", json={"statut": "Confirmed"}),
                        succes="Appointment confirmed.")


def signature_en_png(data_url):
    return base64.b64decode(data_url.split(",", 1)[1])


@st.dialog("Consultation report", width="large")
def dialogue_rapport(rdv):
    """Report to fill in and sign. The appointment only becomes Completed once it is saved."""
    pid = rdv["id"]
    user = st.session_state.get("user", {})
    ui.profil(rdv["patient"], f"Patient #{rdv['patient_id']}", [
        ("Date", rdv["date_rdv"]), ("Doctor", f"Dr {nom_complet(user)}"),
        ("Reason for visit", rdv.get("motif"))])
    st.caption("Fields marked * are required. The appointment becomes Completed once the report is saved.")

    symptomes = st.text_area("Symptoms and clinical findings *", key=f"rp_sym_{pid}")
    st.markdown("**Vital signs** (optional)")
    c1, c2, c3, c4 = st.columns(4)
    tension = c1.text_input("Blood pressure", placeholder="120/80", key=f"rp_ta_{pid}")
    frequence = c2.number_input("Heart rate (bpm)", 0, 250, 0, key=f"rp_fc_{pid}")
    temperature = c3.number_input("Temperature (°C)", 0.0, 45.0, 0.0, step=0.1, format="%.1f", key=f"rp_t_{pid}")
    poids = c4.number_input("Weight (kg)", 0.0, 400.0, 0.0, step=0.5, format="%.1f", key=f"rp_p_{pid}")
    diagnostic = st.text_area("Diagnosis *", key=f"rp_dia_{pid}")
    traitement = st.text_area("Treatment and prescription *", key=f"rp_tr_{pid}")
    recommandations = st.text_area("Recommendations and follow-up", key=f"rp_rec_{pid}")

    st.markdown("**Signature ***")
    ok_s, sig = appel("GET", "/medecins/moi/signature")
    stockee = sig.get("signature") if ok_s and isinstance(sig, dict) else None
    fichier = None
    if stockee and not st.checkbox("Use a different signature", key=f"rp_chg_{pid}"):
        st.image(signature_en_png(stockee), caption="Your saved signature", width=200)
    else:
        fichier = st.file_uploader("Import your signature image (PNG or JPG)", type=["png", "jpg", "jpeg"],
                                   key=f"rp_sig_{pid}")
        if not stockee:
            st.caption("It is saved with your account: you only import it once.")

    if st.button("Save report and complete", type="primary", key=f"rp_ok_{pid}"):
        signature = None
        if fichier is not None:
            octets = fichier.getvalue()
            if len(octets) > 500_000:
                st.error("The signature image is too large (500 KB max).")
                return
            mime = "image/png" if fichier.type == "image/png" else "image/jpeg"
            signature = f"data:{mime};base64,{base64.b64encode(octets).decode()}"
        if not symptomes.strip() or not diagnostic.strip() or not traitement.strip():
            st.error("Symptoms, diagnosis and treatment are required.")
        elif signature is None and not stockee:
            st.error("Import your signature image to sign the report.")
        else:
            envoyer("POST", f"/rendezvous/{pid}/rapport", "Report saved. Appointment completed.", {
                "symptomes": symptomes, "tension": tension, "frequence_cardiaque": frequence or None,
                "temperature": temperature or None, "poids": poids or None, "diagnostic": diagnostic,
                "traitement": traitement, "recommandations": recommandations, "signature": signature})


@st.dialog("Consultation report", width="large")
def dialogue_voir_rapport(rdv_id):
    ok, data = appel("GET", f"/rendezvous/{rdv_id}/rapport")
    if ok:
        ui.rapports([data])
    else:
        erreur(data)


ACTIONS_RDV = {"Pending": "Confirm", "Confirmed": "Complete", "Completed": "View report"}


def table_rdv_medecin(rdvs):
    """One table; each row has the next action: Confirm -> Complete (report) -> View report."""
    if not rdvs:
        ui.vide("No appointments", "Appointments will appear here once booked.")
        return
    lignes = enrichir(rdvs)
    c1, c2 = st.columns([2, 1])
    q = c1.text_input("Search", placeholder="Name, reason, date…", key="med_q").strip().lower()
    statuts = c2.multiselect("Status", list(ui.STATUTS), key="med_s", placeholder="All statuses")
    visibles = [r for r in lignes
                if (not statuts or r["statut"] in statuts)
                and (not q or q in " ".join(str(v) for v in r.values()).lower())]
    if not visibles:
        ui.vide("No match", "Try another search or status.")
        return
    colonnes = [("#", .5), ("Date", 1.1), ("Time", .7), ("Patient", 1.5), ("Patient ID", .9),
                ("Reason", 1.7), ("Priority", .9), ("Status", 1), ("Action", 1.3)]
    largeurs = [w for _, w in colonnes]
    with st.container(key="grid_rdv"):
        with st.container(key="gridhead_rdv"):
            for col, (titre, _) in zip(st.columns(largeurs), colonnes):
                ui.titre_colonne(col, titre)
        for r in visibles:
            with st.container(key=f"gridrow_rdv_{r['id']}"):
                cols = st.columns(largeurs, vertical_alignment="center")
                for col, valeur in zip(cols[:-1], [
                        f"#{r['id']}", ui.e(r["date"]), ui.e(r["heure"]), ui.fort(r["patient"]),
                        f"#{r['patient_id']}", ui.e(r.get("motif")),
                        ui.badge_urgent() if r.get("urgent") else ui.discret("Normal"), ui.badge(r["statut"])]):
                    ui.cellule(col, valeur)
                action = ACTIONS_RDV.get(r["statut"])
                if action is None:
                    ui.cellule(cols[-1], ui.discret("—"))
                elif cols[-1].button(action, key=f"rdvact_{r['id']}"):
                    if r["statut"] == "Pending":
                        confirmer_rdv(r["id"])
                    elif r["statut"] == "Confirmed":
                        dialogue_rapport(r)
                    else:
                        dialogue_voir_rapport(r["id"])


def page_medecin(menu):
    uid = st.session_state.user_id

    if menu == "My appointments":
        ok, rdvs = appel("GET", "/rendezvous/")
        if not ok:
            erreur(rdvs)
            return
        table_rdv_medecin(rdvs)

    elif menu == "My calendar":
        ok, dispos = appel("GET", f"/medecins/{uid}/disponibilites")
        if not ok:
            erreur(dispos)
            dispos = []
        rdvs = liste_api("/rendezvous/")
        calendrier(creneaux_libres(uid), rdvs)
        ui.section("Availability windows")
        c1, c2 = st.columns([3, 1], vertical_alignment="center")
        if c1.button("Add availability", type="primary", icon=":material/add:"):
            dialogue_creneau(dispos)
        passes = c2.toggle("Show past windows", key="voir_passes")
        maintenant = datetime.now().isoformat()
        actifs = [r for r in rdvs if r["statut"] != "Cancelled"]
        lignes = []
        for d in sorted(dispos, key=lambda d: (d["date"], d["heure_debut"])):
            passe = f"{d['date']}T{d['heure_fin']}" < maintenant
            if passe and not passes:
                continue
            nb = sum(1 for r in actifs if r["date_rdv"] == d["date"]
                     and d["heure_debut"] <= r["heure_rdv"] < d["heure_fin"])
            lignes.append((d["id_dispo"], [
                ui.fort(datetime.fromisoformat(d["date"]).strftime("%a %d %b %Y")),
                f"{d['heure_debut'][:5]} – {d['heure_fin'][:5]}",
                ui.pastille_etat("Past" if passe else "Open"), ui.pastille(nb),
            ], [(":material/delete:", "Delete", dialogue_suppression,
                 (f"{d['date']} {d['heure_debut'][:5]}", f"/medecins/moi/disponibilites/{d['id_dispo']}"),
                 nb > 0)]))
        if lignes:
            table_actions("slot", [("Date", 1.6), ("Window", 1.3), ("Status", 1), ("Appointments", 1.2), ("", .6)],
                          lignes)
        else:
            ui.vide("No availability to show", "Add availability to let patients book you.")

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
            ui.section("Consultation reports")
            st.caption(f"Last visit: {dossier.get('date_derniere_visite') or '—'}")
            ui.rapports(dossier.get("rapports", []))
            if dossier.get("observations"):
                ui.section("Observations")
                ui.chronologie(dossier["observations"])
        with droite:
            ui.section("Add an observation / treatment")
            with st.container(key="card_obs"):
                obs = st.text_area("Observations")
                trait = st.text_area("Treatment")
                if st.button("Save observation", type="primary"):
                    resultat_puis_rerun(*appel("POST", f"/dossiers/{pid}/observations",
                                               json={"observations": obs, "traitement": trait}),
                                        succes="Observation added.")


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


# ----------------------------------------------------------------------
# Management tables (services, sub-admins, doctors)
# ----------------------------------------------------------------------
def retenir_mot_de_passe(user_id, mot_de_passe):
    """Passwords are stored hashed: only those typed during this session can be shown."""
    st.session_state.setdefault("mdp_connus", {})[user_id] = mot_de_passe


def mot_de_passe_affiche(user_id, visible):
    connu = st.session_state.get("mdp_connus", {}).get(user_id)
    if connu is None:
        return "Encrypted"
    return connu if visible else "••••••••"


def envoyer(methode, chemin, succes, corps=None, mot_de_passe=None, user_id=None):
    """API call made from a dialog: on error the dialog stays open."""
    ok, data = appel(methode, chemin, json=corps)
    if not ok:
        erreur(data)
        return
    if mot_de_passe:
        retenir_mot_de_passe(user_id or data["id"], mot_de_passe)
    resultat_puis_rerun(ok, data, succes)


@st.dialog("Confirm deletion")
def dialogue_suppression(libelle, chemin):
    st.write(f"Delete **{libelle}**? This cannot be undone.")
    if st.button("Delete", type="primary", icon=":material/delete:"):
        envoyer("DELETE", chemin, "Deleted.")


@st.dialog("New service")
def dialogue_service():
    nom = st.text_input("New service name")
    if st.button("Create service", type="primary"):
        envoyer("POST", "/admin/services", "Service created.", {"nom": nom})


@st.dialog("New sub-admin (head of service)")
def dialogue_nouveau_sous_admin(services):
    c1, c2 = st.columns(2)
    nom = c1.text_input("Last name", key="sa_nom")
    prenom = c2.text_input("First name", key="sa_prenom")
    login = c1.text_input("Login", key="sa_login")
    mdp = c2.text_input("Password", type="password", key="sa_mdp")
    tel = st.text_input("Phone", key="sa_tel")
    choix = {s["nom"]: s["id_service"] for s in services}
    service = st.selectbox("Service managed", list(choix))
    if st.button("Create sub-admin", type="primary"):
        envoyer("POST", "/admin/sous-admins", "Sub-admin created.", {
            "nom": nom, "prenom": prenom, "telephone": tel, "login": login, "mot_de_passe": mdp,
            "service_id": choix[service]}, mot_de_passe=mdp)


@st.dialog("New doctor")
def dialogue_nouveau_medecin(services):
    c1, c2 = st.columns(2)
    nom = c1.text_input("Last name", key="m_nom")
    prenom = c2.text_input("First name", key="m_prenom")
    spec = c1.text_input("Specialty")
    tel = c2.text_input("Phone", key="m_tel")
    login = c1.text_input("Login", key="m_login")
    mdp = c2.text_input("Password", type="password", key="m_mdp")
    service_id = None
    if st.session_state.role == "admin" and services:
        choix = {s["nom"]: s["id_service"] for s in services}
        service_id = choix[st.selectbox("Service", list(choix))]
    if st.button("Create doctor", type="primary"):
        envoyer("POST", "/medecins/", "Doctor created.", {
            "nom": nom, "prenom": prenom, "specialite": spec, "telephone": tel,
            "login": login, "mot_de_passe": mdp, "service_id": service_id}, mot_de_passe=mdp)


@st.dialog("Edit account")
def dialogue_modification(personne, services, type_compte):
    """type_compte: 'sous-admin' or 'doctor'."""
    pid = personne["id"]
    c1, c2 = st.columns(2)
    nom = c1.text_input("Last name", personne.get("nom") or "", key=f"e_nom_{pid}")
    prenom = c2.text_input("First name", personne.get("prenom") or "", key=f"e_prenom_{pid}")
    tel = c1.text_input("Phone", personne.get("telephone") or "", key=f"e_tel_{pid}")
    c2.text_input("Login (cannot be changed)", personne.get("login") or "", disabled=True, key=f"e_login_{pid}")
    corps = {}
    if type_compte == "doctor":
        corps["specialite"] = st.text_input("Specialty", personne.get("specialite") or "", key=f"e_spec_{pid}")
    if st.session_state.role == "admin" and services:
        ids = [s["id_service"] for s in services]
        noms = {s["id_service"]: s["nom"] for s in services}
        actuel = personne.get("service_id")
        corps["service_id"] = st.selectbox("Service", ids, format_func=noms.get, key=f"e_serv_{pid}",
                                           index=ids.index(actuel) if actuel in ids else 0)
    mdp = st.text_input("New password (leave empty to keep the current one)", type="password", key=f"e_mdp_{pid}")
    if st.button("Save changes", type="primary"):
        if not nom.strip() or not prenom.strip():
            st.error("Last name and first name are required.")
            return
        corps.update({"nom": nom, "prenom": prenom, "telephone": tel})
        if mdp:
            corps["mot_de_passe"] = mdp
        chemin = f"/medecins/{pid}" if type_compte == "doctor" else f"/admin/sous-admins/{pid}"
        envoyer("PUT", chemin, "Changes saved.", corps, mot_de_passe=mdp or None, user_id=pid)


def table_actions(cle, colonnes, lignes):
    """colonnes: [(title, width)] ; lignes: [(row_id, [cells], [(icon, help, callback, args[, disabled])])]."""
    largeurs = [w for _, w in colonnes]
    with st.container(key=f"grid_{cle}"):
        with st.container(key=f"gridhead_{cle}"):
            for col, (titre, _) in zip(st.columns(largeurs), colonnes):
                ui.titre_colonne(col, titre)
        for ident, cellules, actions in lignes:
            with st.container(key=f"gridrow_{cle}_{ident}"):
                cols = st.columns(largeurs, vertical_alignment="center")
                for col, valeur in zip(cols, cellules):
                    ui.cellule(col, valeur)
                with cols[-1]:
                    for col, (icone, aide, action, args, *autres) in zip(st.columns(len(actions)), actions):
                        if col.button("", icon=icone, help=aide, key=f"{cle}_{aide}_{ident}",
                                      disabled=bool(autres and autres[0])):
                            action(*args)


def page_services(role):
    ok, services = appel("GET", "/admin/services")
    if not ok:
        erreur(services)
        return
    if role == "admin" and st.button("Create service", type="primary", icon=":material/add:"):
        dialogue_service()
    if not services:
        ui.vide("No service yet", "Create the first department of your clinic.", "grid")
        return
    ok_sa, subs = appel("GET", "/admin/sous-admins")
    chefs = {s["id"]: s for s in subs} if ok_sa else {}
    lignes = []
    for s in services:
        chef = chefs.get(s.get("sous_admin_id"))
        lignes.append((s["id_service"], [
            f"#{s['id_service']}", ui.fort(s["nom"]), ui.pastille(s.get("nb_medecins", 0)),
            ui.personne(nom_complet(chef), f"ID #{chef['id']}") if chef else ui.discret("Not assigned"),
        ], [(":material/delete:", "Delete", dialogue_suppression,
             (s["nom"], f"/admin/services/{s['id_service']}"))]))
    table_actions("serv", [("ID", .6), ("Service", 2), ("Doctors", 1), ("Sub-admin", 2.2), ("", .6)], lignes)


def page_sous_admins():
    ok, subs = appel("GET", "/admin/sous-admins")
    if not ok:
        erreur(subs)
        return
    ok_s, services = appel("GET", "/admin/services")
    services = services if ok_s else []
    c1, c2 = st.columns([3, 1], vertical_alignment="center")
    if c1.button("Create sub-admin", type="primary", icon=":material/add:", disabled=not services):
        dialogue_nouveau_sous_admin(services)
    visible = c2.toggle("Show passwords", key="voir_mdp")
    if not services:
        st.caption("Create a service first.")
    if not subs:
        ui.vide("No sub-admin yet", "A sub-admin always manages one service.", "users")
        return
    noms_s = {s["id_service"]: s["nom"] for s in services}
    lignes = [(s["id"], [
        f"#{s['id']}", ui.personne(nom_complet(s), s.get("telephone") or "No phone"), ui.code(s.get("login")),
        ui.code(mot_de_passe_affiche(s["id"], visible)), ui.fort(noms_s.get(s.get("service_id"), "—")),
    ], [(":material/edit:", "Edit", dialogue_modification, (s, services, "sub-admin")),
        (":material/delete:", "Delete", dialogue_suppression,
         (nom_complet(s), f"/admin/sous-admins/{s['id']}"))]) for s in subs]
    table_actions("sub", [("ID", .55), ("Name", 2), ("Login", 1.2), ("Password", 1.3), ("Service", 1.3), ("", 1.1)],
                  lignes)
    ui.note_mots_de_passe()


def prochain_texte(iso):
    """'2026-12-07T19:00:00' -> 'Mon 07 Dec · 19:00' (None when the doctor has no free time)."""
    return datetime.fromisoformat(iso).strftime("%a %d %b · %H:%M") if iso else None


def page_medecins(role):
    ok, medecins = appel("GET", "/medecins/", params={"prochain": "true"})
    if not ok:
        erreur(medecins)
        return
    ok_s, services = appel("GET", "/admin/services")
    services = services if ok_s else []
    admin = role == "admin"  # passwords and specialty filter stay on the general admin side
    c1, c2 = st.columns([3, 1], vertical_alignment="center")
    if c1.button("Add doctor", type="primary", icon=":material/add:"):
        dialogue_nouveau_medecin(services)
    visible = c2.toggle("Show passwords", key="voir_mdp") if admin else False
    if not medecins:
        ui.vide("No doctor yet", "Add the first doctor.", "doctor")
        return
    if admin:
        c1, c2 = st.columns([2, 1])
    else:
        c1 = st.container()
    q = c1.text_input("Search a doctor", placeholder="Name or ID…", key="doc_q").strip().lower()
    spec = "All specialties"
    if admin:
        specs = sorted({m["specialite"] for m in medecins if m.get("specialite")})
        spec = c2.selectbox("Specialty filter", ["All specialties"] + specs, key="doc_spec")
    noms_s = {s["id_service"]: s["nom"] for s in services}
    lignes = []
    for m in medecins:
        if q and q.lstrip("#") != str(m["id"]) and q not in nom_complet(m).lower():
            continue
        if spec != "All specialties" and m.get("specialite") != spec:
            continue
        cellules = [
            f"#{m['id']}", ui.personne(f"Dr {nom_complet(m)}", m.get("telephone") or "No phone"),
            ui.double(m.get("specialite") or "—", noms_s.get(m.get("service_id"), "—")),
            ui.code(m.get("login")),
        ]
        if admin:
            cellules.append(ui.code(mot_de_passe_affiche(m["id"], visible)))
        cellules.append(ui.disponible(prochain_texte(m.get("prochain_creneau"))))
        lignes.append((m["id"], cellules, [
            (":material/edit:", "Edit", dialogue_modification, (m, services, "doctor")),
            (":material/delete:", "Delete", dialogue_suppression,
             (f"Dr {nom_complet(m)}", f"/medecins/{m['id']}"))]))
    if not lignes:
        ui.vide("No match", "Try another name or ID.", "doctor")
        return
    colonnes = [("ID", .55), ("Doctor", 1.9), ("Specialty", 1.4), ("Login", 1)]
    if admin:
        colonnes.append(("Password", 1.2))
    colonnes += [("Next free time", 1.5), ("", 1.1)]
    table_actions("doc", colonnes, lignes)
    if admin:
        ui.note_mots_de_passe()


def page_admin(menu):
    role = st.session_state.role

    if menu == "Services":
        page_services(role)

    elif menu == "Sub-admins":
        page_sous_admins()

    elif menu == "Doctors":
        page_medecins(role)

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
    "medecin": ["Dashboard", "My appointments", "My calendar", "Medical records"],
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
    "Medical records": "Open a patient's file, review their history and add observations and treatments.",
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