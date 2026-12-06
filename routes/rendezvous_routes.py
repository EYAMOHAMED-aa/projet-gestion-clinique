from datetime import date, datetime, time
from flask import Blueprint, request, jsonify, g
from config import db
from models import (
    RendezVous, Disponibilite, Medecin, DossierMedical, RapportConsultation,
    SignatureMedecin,
)
from routes.auth import login_required
from scheduling import DUREE, signature_valide

rendezvous_bp = Blueprint("rendezvous", __name__)

EN_ATTENTE = "Pending"
CONFIRME = "Confirmed"
TERMINE = "Completed"
ANNULE = "Cancelled"


def _lire_date_heure(data):
    """Returns (date, time) from {"date": "YYYY-MM-DD", "heure": "HH:MM"} or None."""
    try:
        jour = date.fromisoformat(str(data["date"]))
        heure = time.fromisoformat(str(data["heure"])).replace(second=0, microsecond=0)
    except (KeyError, ValueError, TypeError):
        return None
    return jour, heure


def _verifier_creneau(patient_id, medecin_id, jour, heure, ignorer_id=None):
    """
    Cas d'utilisation « Vérifier la disponibilité du médecin » (include).
    An appointment lasts 30 minutes and must:
      - not be in the past,
      - lie entirely inside one of the doctor's availability windows,
      - not be a second appointment of the same patient with this doctor on that day,
      - not overlap another appointment of this doctor (next one >= 30 min later).
    Returns (fenetre, None) or (None, error response).
    """
    if db.session.get(Medecin, medecin_id) is None:
        return None, (jsonify({"message": "Doctor not found"}), 404)

    debut = datetime.combine(jour, heure)
    fin = debut + DUREE

    if debut < datetime.now():
        return None, (jsonify({"message": "This time is already in the past"}), 400)

    fenetre = None
    if fin.date() == jour:
        fenetre = Disponibilite.query.filter(
            Disponibilite.medecin_id == medecin_id,
            Disponibilite.date == jour,
            Disponibilite.heure_debut <= heure,
            Disponibilite.heure_fin >= fin.time(),
        ).first()
    if fenetre is None:
        return None, (jsonify({
            "message": "The doctor is not available at this time. Appointments last 30 minutes "
                       "and must fit inside an availability window."
        }), 409)

    autres = RendezVous.query.filter(
        RendezVous.medecin_id == medecin_id,
        RendezVous.date_rdv == jour,
        RendezVous.statut != ANNULE,
    )
    if ignorer_id is not None:
        autres = autres.filter(RendezVous.id_rdv != ignorer_id)
    autres = autres.all()

    if any(r.patient_id == patient_id for r in autres):
        return None, (jsonify({
            "message": "You already have an appointment with this doctor on this day."
        }), 409)

    for r in autres:
        if abs(datetime.combine(r.date_rdv, r.heure_rdv) - debut) < DUREE:
            return None, (jsonify({
                "message": "This doctor already has an appointment around that time. "
                           "Appointments last 30 minutes: choose a time at least 30 minutes "
                           "before or after it."
            }), 409)

    return fenetre, None


# GET : afficher les rendez-vous selon le rôle
#   patient -> les siens | médecin -> les siens | sous-admin -> ceux de son service | admin -> tous
@rendezvous_bp.route("/", methods=["GET"])
@login_required()
def get_rendezvous():
    query = RendezVous.query
    user = g.user

    if user.role == "patient":
        query = query.filter(RendezVous.patient_id == user.id_utilisateur)
    elif user.role == "medecin":
        query = query.filter(RendezVous.medecin_id == user.id_utilisateur)
    elif user.role == "sousadmin":
        ids = db.session.query(Medecin.id_utilisateur).filter(
            Medecin.service_id == user.service_id
        )
        query = query.filter(RendezVous.medecin_id.in_(ids))

    if request.args.get("statut"):
        query = query.filter(RendezVous.statut == request.args["statut"])

    rdvs = query.order_by(RendezVous.date_rdv, RendezVous.heure_rdv).all()

    return jsonify([r.to_dict() for r in rdvs]), 200


# POST : prendre un rendez-vous (patient)
# Corps : {"medecin_id": 3, "date": "2026-12-07", "heure": "19:10", "motif": "...", "urgent": false}
@rendezvous_bp.route("/", methods=["POST"])
@login_required("patient")
def add_rendezvous():
    data = request.get_json(silent=True) or {}

    if not (data.get("motif") or "").strip():
        return jsonify({"message": "The reason for the visit is required"}), 400

    moment = _lire_date_heure(data)
    if moment is None or not isinstance(data.get("medecin_id"), int):
        return jsonify({"message": "medecin_id, date (YYYY-MM-DD) and heure (HH:MM) are required"}), 400
    jour, heure = moment

    fenetre, erreur = _verifier_creneau(g.user.id_utilisateur, data["medecin_id"], jour, heure)
    if erreur:
        return erreur

    rdv = RendezVous(
        patient_id=g.user.id_utilisateur,
        medecin_id=data["medecin_id"],
        disponibilite_id=fenetre.id_dispo,
        date_rdv=jour,
        heure_rdv=heure,
        motif=data["motif"].strip(),
        urgent=bool(data.get("urgent", False)),
        statut=EN_ATTENTE,
    )

    db.session.add(rdv)
    db.session.commit()

    return jsonify({"message": "Appointment booked", "id": rdv.id_rdv}), 201


# PUT : modifier un rendez-vous (patient) : nouvelle date / heure et/ou nouveau motif
@rendezvous_bp.route("/<int:id>", methods=["PUT"])
@login_required("patient")
def update_rendezvous(id):
    rdv = db.session.get(RendezVous, id)

    if rdv is None or rdv.patient_id != g.user.id_utilisateur:
        return jsonify({"message": "Appointment not found"}), 404

    if rdv.statut in (ANNULE, TERMINE):
        return jsonify({"message": f"Cannot modify a {rdv.statut.lower()} appointment"}), 409

    data = request.get_json(silent=True) or {}

    if "date" in data or "heure" in data:
        moment = _lire_date_heure({
            "date": data.get("date", rdv.date_rdv.isoformat()),
            "heure": data.get("heure", rdv.heure_rdv.strftime("%H:%M")),
        })
        if moment is None:
            return jsonify({"message": "Invalid date or time"}), 400
        jour, heure = moment

        if (jour, heure) != (rdv.date_rdv, rdv.heure_rdv.replace(second=0, microsecond=0)):
            fenetre, erreur = _verifier_creneau(
                g.user.id_utilisateur, rdv.medecin_id, jour, heure, ignorer_id=rdv.id_rdv
            )
            if erreur:
                return erreur
            rdv.disponibilite_id = fenetre.id_dispo
            rdv.date_rdv = jour
            rdv.heure_rdv = heure
            rdv.statut = EN_ATTENTE  # le médecin doit reconfirmer

    rdv.motif = data.get("motif", rdv.motif)
    rdv.urgent = bool(data.get("urgent", rdv.urgent))

    db.session.commit()

    return jsonify({"message": "Appointment updated"}), 200


# DELETE : annuler un rendez-vous (patient ou médecin concerné) ; le créneau redevient libre
@rendezvous_bp.route("/<int:id>", methods=["DELETE"])
@login_required("patient", "medecin")
def cancel_rendezvous(id):
    rdv = db.session.get(RendezVous, id)

    if rdv is None:
        return jsonify({"message": "Appointment not found"}), 404

    concerne = (
        (g.user.role == "patient" and rdv.patient_id == g.user.id_utilisateur)
        or (g.user.role == "medecin" and rdv.medecin_id == g.user.id_utilisateur)
    )
    if not concerne:
        return jsonify({"message": "Access denied"}), 403

    if rdv.statut == TERMINE:
        return jsonify({"message": "A completed appointment cannot be cancelled"}), 409

    rdv.statut = ANNULE
    db.session.commit()

    return jsonify({"message": "Appointment cancelled"}), 200


# PUT : le médecin confirme un de ses rendez-vous (Pending -> Confirmed)
# Completing goes through the consultation report (POST /<id>/rapport).
@rendezvous_bp.route("/<int:id>/statut", methods=["PUT"])
@login_required("medecin")
def update_statut(id):
    rdv = db.session.get(RendezVous, id)

    if rdv is None or rdv.medecin_id != g.user.id_utilisateur:
        return jsonify({"message": "Appointment not found"}), 404

    statut = (request.get_json(silent=True) or {}).get("statut")

    if statut == TERMINE:
        return jsonify({
            "message": "An appointment is completed by saving its signed consultation report"
        }), 400

    if statut != CONFIRME:
        return jsonify({"message": f"Allowed status: {CONFIRME}"}), 400

    if rdv.statut != EN_ATTENTE:
        return jsonify({"message": "Only a pending appointment can be confirmed"}), 409

    rdv.statut = CONFIRME
    db.session.commit()

    return jsonify({"message": "Appointment confirmed"}), 200


def _nombre(data, cle, type_, mini, maxi):
    """Optional number: empty or 0 means "not measured". Raises ValueError when invalid."""
    brut = data.get(cle)
    if brut in (None, "", 0, 0.0):
        return None
    valeur = type_(brut)
    if not mini <= valeur <= maxi:
        raise ValueError(cle)
    return valeur


# POST : le médecin rédige et signe le rapport -> le rendez-vous passe à « Completed »
@rendezvous_bp.route("/<int:id>/rapport", methods=["POST"])
@login_required("medecin")
def add_rapport(id):
    rdv = db.session.get(RendezVous, id)

    if rdv is None or rdv.medecin_id != g.user.id_utilisateur:
        return jsonify({"message": "Appointment not found"}), 404

    if rdv.statut == ANNULE:
        return jsonify({"message": "This appointment is cancelled"}), 409
    if rdv.statut == TERMINE:
        return jsonify({"message": "This appointment is already completed"}), 409
    if rdv.statut != CONFIRME:
        return jsonify({"message": "Confirm the appointment before completing it"}), 409

    data = request.get_json(silent=True) or {}

    textes = {}
    for champ, libelle in (("symptomes", "Symptoms and clinical findings"),
                           ("diagnostic", "Diagnosis"),
                           ("traitement", "Treatment and prescription")):
        textes[champ] = (data.get(champ) or "").strip()
        if not textes[champ]:
            return jsonify({"message": f"Required field: {libelle}"}), 400

    try:
        frequence = _nombre(data, "frequence_cardiaque", int, 20, 300)
        temperature = _nombre(data, "temperature", float, 25, 45)
        poids = _nombre(data, "poids", float, 0.5, 500)
    except (ValueError, TypeError) as exc:
        return jsonify({"message": f"Invalid vital sign: {exc}"}), 400

    # Signature: a new image replaces the saved one, otherwise the saved one is reused
    medecin_id = g.user.id_utilisateur
    stockee = db.session.get(SignatureMedecin, medecin_id)
    signature = data.get("signature")

    if signature:
        if not signature_valide(signature):
            return jsonify({"message": "The signature must be a PNG or JPEG image (500 KB max)"}), 400
        if stockee:
            stockee.image = signature
        else:
            db.session.add(SignatureMedecin(medecin_id=medecin_id, image=signature))
    elif stockee:
        signature = stockee.image
    else:
        return jsonify({"message": "A signature is required: import your signature image"}), 400

    patient = rdv.patient
    if patient.dossier is None:
        patient.dossier = DossierMedical()
        db.session.flush()

    rapport = RapportConsultation(
        rdv_id=rdv.id_rdv,
        dossier_id=patient.dossier.id_dossier,
        medecin_id=medecin_id,
        date=rdv.date_rdv,
        motif=rdv.motif,
        tension=(data.get("tension") or "").strip()[:20] or None,
        frequence_cardiaque=frequence,
        temperature=temperature,
        poids=poids,
        recommandations=(data.get("recommandations") or "").strip() or None,
        signature=signature,
        **textes,
    )
    patient.dossier.date_derniere_visite = rdv.date_rdv
    rdv.statut = TERMINE

    db.session.add(rapport)
    db.session.commit()

    return jsonify({"message": "Report saved and appointment completed",
                    "id": rapport.id_rapport_consultation}), 201


# GET : consulter le rapport d'un rendez-vous (le patient concerné ou un médecin)
@rendezvous_bp.route("/<int:id>/rapport", methods=["GET"])
@login_required("patient", "medecin")
def get_rapport(id):
    rdv = db.session.get(RendezVous, id)

    if rdv is None or (g.user.role == "patient" and rdv.patient_id != g.user.id_utilisateur):
        return jsonify({"message": "Appointment not found"}), 404

    if rdv.rapport_consultation is None:
        return jsonify({"message": "No report for this appointment"}), 404

    return jsonify(rdv.rapport_consultation.to_dict()), 200