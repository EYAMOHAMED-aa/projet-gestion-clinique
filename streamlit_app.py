"""
MediClinic - Streamlit interface of the clinic management application.
It calls the Flask API (python app.py): start the API first, then run

    streamlit run streamlit_app.py
"""
import requests
import streamlit as st

API = "http://127.0.0.1:5000"

st.set_page_config(page_title="MediClinic", page_icon="🏥", layout="wide")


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


def tableau(donnees):
    if donnees:
        st.dataframe(donnees, use_container_width=True, hide_index=True)
    else:
        st.info("No data.")


# ----------------------------------------------------------------------
# Login / account creation
# ----------------------------------------------------------------------
def page_connexion():
    st.title("🏥 MediClinic")
    st.caption("Clinic management application")
    onglet_login, onglet_compte = st.tabs(["Log in", "Create a patient account"])

    with onglet_login:
        login = st.text_input("Login", key="l_login")
        mdp = st.text_input("Password", type="password", key="l_mdp")
        if st.button("Log in", type="primary"):
            ok, data = appel("POST", "/auth/login", json={"login": login, "mot_de_passe": mdp})
            if ok:
                st.session_state.role = data["role"]
                st.session_state.user_id = data["id"]
                ok_me, me = appel("GET", "/auth/me")
                st.session_state.user = me if ok_me else {}
                st.rerun()
            else:
                st.error(data.get("message", "Error"))

    with onglet_compte:
        c1, c2 = st.columns(2)
        nom = c1.text_input("Last name")
        prenom = c2.text_input("First name")
        tel = c1.text_input("Phone")
        age = c2.number_input("Age", min_value=0, max_value=120, value=0)
        adresse = st.text_input("Address")
        antecedents = st.text_area("Medical history")
        login_n = c1.text_input("Login", key="r_login")
        mdp_n = c2.text_input("Password (8 characters min.)", type="password", key="r_mdp")
        if st.button("Create account"):
            resultat(*appel("POST", "/auth/register", json={
                "nom": nom, "prenom": prenom, "telephone": tel, "age": age or None,
                "adresse": adresse, "antecedents": antecedents,
                "login": login_n, "mot_de_passe": mdp_n,
            }))


# ----------------------------------------------------------------------
# Patient
# ----------------------------------------------------------------------
def page_patient(menu):
    uid = st.session_state.user_id

    if menu == "Book an appointment":
        ok, medecins = appel("GET", "/medecins/")
        if not ok or not medecins:
            st.info("No doctor available.")
            return
        choix = {f"Dr {m['prenom']} {m['nom']} ({m.get('specialite') or '—'})": m["id"] for m in medecins}
        nom_m = st.selectbox("Doctor", list(choix))
        ok, dispos = appel("GET", f"/medecins/{choix[nom_m]}/disponibilites", params={"libre": "true"})
        if not ok or not dispos:
            st.info("This doctor has no free time slot.")
            return
        creneaux = {f"{d['date']} from {d['heure_debut']} to {d['heure_fin']}": d["id_dispo"] for d in dispos}
        creneau = st.selectbox("Time slot", list(creneaux))
        motif = st.text_input("Reason for visit")
        if st.button("Book", type="primary"):
            resultat(*appel("POST", "/rendezvous/", json={
                "disponibilite_id": creneaux[creneau], "medecin_id": choix[nom_m], "motif": motif}),
                succes="Appointment booked.")

    elif menu == "My appointments":
        ok, rdvs = appel("GET", "/rendezvous/")
        tableau(rdvs if ok else [])
        if ok and rdvs:
            actifs = {f"#{r['id']} – {r['date_rdv']} {r['heure_rdv']} ({r['statut']})": r["id"]
                      for r in rdvs if r["statut"] != "Cancelled"}
            if actifs:
                choix = st.selectbox("Appointment to cancel", list(actifs))
                if st.button("Cancel this appointment"):
                    resultat(*appel("DELETE", f"/rendezvous/{actifs[choix]}"), succes="Appointment cancelled.")
                    st.rerun()

    elif menu == "My medical history":
        ok, data = appel("GET", f"/patients/{uid}/historique")
        if not ok:
            st.error(data.get("message", "Error"))
            return
        st.subheader("My information")
        st.json(data.get("patient", {}))
        dossier = data.get("dossier")
        if dossier:
            st.write("Last visit:", dossier.get("date_derniere_visite") or "—")
            st.subheader("Observations")
            tableau(dossier.get("observations", []))


# ----------------------------------------------------------------------
# Doctor
# ----------------------------------------------------------------------
def page_medecin(menu):
    uid = st.session_state.user_id

    if menu == "My appointments":
        ok, rdvs = appel("GET", "/rendezvous/")
        tableau(rdvs if ok else [])
        if ok and rdvs:
            choix = {f"#{r['id']} – {r['date_rdv']} {r['heure_rdv']} ({r['statut']})": r["id"] for r in rdvs}
            sel = st.selectbox("Appointment", list(choix))
            nouveau = st.radio("New status", ["Confirmed", "Completed"], horizontal=True)
            if st.button("Update status"):
                resultat(*appel("PUT", f"/rendezvous/{choix[sel]}/statut", json={"statut": nouveau}))
                st.rerun()

    elif menu == "My calendar":
        ok, dispos = appel("GET", f"/medecins/{uid}/disponibilites")
        tableau(dispos if ok else [])
        st.subheader("Add a time slot")
        c1, c2, c3 = st.columns(3)
        jour = c1.date_input("Date")
        debut = c2.time_input("Start")
        fin = c3.time_input("End")
        if st.button("Add", type="primary"):
            resultat(*appel("POST", "/medecins/moi/disponibilites", json={
                "date": jour.isoformat(), "heure_debut": debut.strftime("%H:%M:%S"),
                "heure_fin": fin.strftime("%H:%M:%S")}), succes="Time slot added.")
            st.rerun()
        if ok and dispos:
            choix = {f"#{d['id_dispo']} – {d['date']} {d['heure_debut']}": d["id_dispo"] for d in dispos}
            sel = st.selectbox("Time slot to delete", list(choix))
            if st.button("Delete time slot"):
                resultat(*appel("DELETE", f"/medecins/moi/disponibilites/{choix[sel]}"), succes="Deleted.")
                st.rerun()

    elif menu == "Medical records":
        patient_id = st.number_input("Patient ID", min_value=1, step=1)
        if st.button("Show record"):
            st.session_state.dossier_patient = int(patient_id)
        pid = st.session_state.get("dossier_patient")
        if pid:
            ok, dossier = appel("GET", f"/dossiers/{pid}")
            if not ok:
                st.error(dossier.get("message", "Error"))
                return
            st.write("Last visit:", dossier.get("date_derniere_visite") or "—")
            tableau(dossier.get("observations", []))
            st.subheader("Add an observation / treatment")
            obs = st.text_area("Observations")
            trait = st.text_area("Treatment")
            if st.button("Save observation", type="primary"):
                resultat(*appel("POST", f"/dossiers/{pid}/observations",
                                json={"observations": obs, "traitement": trait}),
                         succes="Observation added.")
                st.rerun()

    elif menu == "Patient history":
        patient_id = st.number_input("Patient ID", min_value=1, step=1, key="h_pid")
        if st.button("Show history"):
            ok, data = appel("GET", f"/patients/{int(patient_id)}/historique")
            if ok:
                st.json(data.get("patient", {}))
                if data.get("dossier"):
                    tableau(data["dossier"].get("observations", []))
            else:
                st.error(data.get("message", "Error"))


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
            colonne.download_button(f"Export {fmt.upper()}", contenu,
                                    file_name=f"{etiquette}.{fmt}", mime=mime)
        else:
            colonne.warning(contenu.get("message", "Export failed") if isinstance(contenu, dict) else "Export failed")


def page_admin(menu):
    role = st.session_state.role

    if menu == "Services":
        ok, services = appel("GET", "/admin/services")
        tableau(services if ok else [])
        if role == "admin":
            nom = st.text_input("New service name")
            if st.button("Create service", type="primary"):
                resultat(*appel("POST", "/admin/services", json={"nom": nom}), succes="Service created.")
                st.rerun()
            if ok and services:
                choix = {s["nom"]: s["id_service"] for s in services}
                sel = st.selectbox("Service to delete", list(choix))
                if st.button("Delete service"):
                    resultat(*appel("DELETE", f"/admin/services/{choix[sel]}"), succes="Deleted.")
                    st.rerun()

    elif menu == "Sub-admins":
        ok, subs = appel("GET", "/admin/sous-admins")
        tableau(subs if ok else [])
        ok_s, services = appel("GET", "/admin/services")
        st.subheader("Add a sub-admin (head of service)")
        if not ok_s or not services:
            st.info("Create a service first.")
            return
        c1, c2 = st.columns(2)
        nom = c1.text_input("Last name", key="sa_nom")
        prenom = c2.text_input("First name", key="sa_prenom")
        login = c1.text_input("Login", key="sa_login")
        mdp = c2.text_input("Password", type="password", key="sa_mdp")
        choix_s = {s["nom"]: s["id_service"] for s in services}
        service = st.selectbox("Service managed", list(choix_s))
        if st.button("Create sub-admin", type="primary"):
            resultat(*appel("POST", "/admin/sous-admins", json={
                "nom": nom, "prenom": prenom, "login": login, "mot_de_passe": mdp,
                "service_id": choix_s[service]}), succes="Sub-admin created.")
            st.rerun()
        if ok and subs:
            choix = {f"{s['prenom']} {s['nom']} (#{s['id']})": s["id"] for s in subs}
            sel = st.selectbox("Sub-admin to delete", list(choix))
            if st.button("Delete sub-admin"):
                resultat(*appel("DELETE", f"/admin/sous-admins/{choix[sel]}"), succes="Deleted.")
                st.rerun()

    elif menu == "Doctors":
        ok, medecins = appel("GET", "/medecins/")
        tableau(medecins if ok else [])
        st.subheader("Add a doctor")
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
            resultat(*appel("POST", "/medecins/", json={
                "nom": nom, "prenom": prenom, "specialite": spec, "telephone": tel,
                "login": login, "mot_de_passe": mdp, "service_id": service_id}),
                succes="Doctor created.")
            st.rerun()
        if ok and medecins:
            choix = {f"Dr {m['prenom']} {m['nom']} (#{m['id']})": m["id"] for m in medecins}
            sel = st.selectbox("Doctor to delete", list(choix))
            if st.button("Delete doctor"):
                resultat(*appel("DELETE", f"/medecins/{choix[sel]}"), succes="Deleted.")
                st.rerun()

    elif menu == "Service appointments":
        ok, rdvs = appel("GET", "/rendezvous/")
        tableau(rdvs if ok else [])

    elif menu == "Service report":
        params = {}
        if role == "admin":
            ok_s, services = appel("GET", "/admin/services")
            if not ok_s or not services:
                st.info("No service.")
                return
            choix_s = {s["nom"]: s["id_service"] for s in services}
            params["service_id"] = choix_s[st.selectbox("Service", list(choix_s))]
        if st.button("Generate report", type="primary"):
            st.session_state.rapport_service = appel("GET", "/admin/rapports/service", params=params)
        rapport = st.session_state.get("rapport_service")
        if rapport:
            ok, data = rapport
            if ok:
                st.json(data)
                telecharger_rapport("/admin/rapports/service", params, "rapport_service")
            else:
                st.error(data.get("message", "Error"))

    elif menu == "Global report":
        if st.button("Generate global report", type="primary"):
            st.session_state.rapport_global = appel("GET", "/admin/rapports/global")
        rapport = st.session_state.get("rapport_global")
        if rapport:
            ok, data = rapport
            if ok:
                st.json(data)
                telecharger_rapport("/admin/rapports/global", {}, "rapport_global")
            else:
                st.error(data.get("message", "Error"))


# ----------------------------------------------------------------------
# Application principale
# ----------------------------------------------------------------------
MENUS = {
    "patient": ["Book an appointment", "My appointments", "My medical history"],
    "medecin": ["My appointments", "My calendar", "Medical records", "Patient history"],
    "sousadmin": ["Doctors", "Service appointments", "Service report"],
    "admin": ["Services", "Sub-admins", "Doctors", "Global report", "Service report"],
}
PAGES = {"patient": page_patient, "medecin": page_medecin,
         "sousadmin": page_admin, "admin": page_admin}


def main():
    if "role" not in st.session_state:
        page_connexion()
        return

    role = st.session_state.role
    user = st.session_state.get("user", {})

    with st.sidebar:
        st.write(f"👤 **{user.get('prenom', '')} {user.get('nom', '')}**")
        st.caption(f"Role: {role}")
        menu = st.radio("Menu", MENUS[role])
        if st.button("Log out"):
            appel("POST", "/auth/logout")
            st.session_state.clear()
            st.rerun()

    st.title(menu)
    PAGES[role](menu)


main()