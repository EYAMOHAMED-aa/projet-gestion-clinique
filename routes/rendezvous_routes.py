from datetime import datetime
from flask import Blueprint, request, jsonify, g
from config import db
from models import RendezVous, Disponibilite, Medecin
from routes.auth import login_required

rendezvous_bp = Blueprint("rendezvous", __name__)

EN_ATTENTE = "Pending"
CONFIRME = "Confirmed"
TERMINE = "Completed"
ANNULE = "Cancelled"


def _verifier_disponibilite(dispo_id, medecin_id=None):
    """
    Cas d'utilisation « Vérifier la disponibilité du médecin » (include).
    Retourne (disponibilite, None) si le créneau est réservable,
    sinon (None, réponse d'erreur).
    """
    dispo = db.session.get(Disponibilite, dispo_id) if isinstance(dispo_id, int) else None

    if dispo is None:
        return None, (jsonify({"message": "Availability not found"}), 404)

    if medecin_id is not None and dispo.medecin_id != medecin_id:
        return None, (jsonify({"message": "This time slot does not belong to this doctor"}), 400)

    if not dispo.est_libre:
        return None, (jsonify({"message": "Time slot already booked"}), 409)

    if datetime.combine(dispo.date, dispo.heure_debut) < datetime.now():
        return None, (jsonify({"message": "This time slot is already in the past"}), 400)

    return dispo, None


def _liberer(rdv):
    if rdv.disponibilite:
        rdv.disponibilite.est_libre = True
    rdv.disponibilite_id = None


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
# Corps : {"disponibilite_id": 12, "motif": "...", "medecin_id": 3 (optionnel)}
@rendezvous_bp.route("/", methods=["POST"])
@login_required("patient")
def add_rendezvous():
    data = request.get_json(silent=True) or {}

    dispo, erreur = _verifier_disponibilite(data.get("disponibilite_id"), data.get("medecin_id"))
    if erreur:
        return erreur

    rdv = RendezVous(
        patient_id=g.user.id_utilisateur,
        medecin_id=dispo.medecin_id,
        disponibilite_id=dispo.id_dispo,
        date_rdv=dispo.date,
        heure_rdv=dispo.heure_debut,
        motif=data.get("motif"),
        statut=EN_ATTENTE,
    )
    dispo.est_libre = False

    db.session.add(rdv)
    db.session.commit()

    return jsonify({"message": "Appointment booked", "id": rdv.id_rdv}), 201


# PUT : modifier un rendez-vous (patient) : nouveau créneau et/ou nouveau motif
@rendezvous_bp.route("/<int:id>", methods=["PUT"])
@login_required("patient")
def update_rendezvous(id):
    rdv = db.session.get(RendezVous, id)

    if rdv is None or rdv.patient_id != g.user.id_utilisateur:
        return jsonify({"message": "Appointment not found"}), 404

    if rdv.statut in (ANNULE, TERMINE):
        return jsonify({"message": f"Cannot modify a {rdv.statut.lower()} appointment"}), 409

    data = request.get_json(silent=True) or {}

    nouvelle_dispo_id = data.get("disponibilite_id")

    if nouvelle_dispo_id is not None and nouvelle_dispo_id != rdv.disponibilite_id:
        dispo, erreur = _verifier_disponibilite(nouvelle_dispo_id)
        if erreur:
            return erreur

        _liberer(rdv)
        dispo.est_libre = False
        rdv.disponibilite_id = dispo.id_dispo
        rdv.medecin_id = dispo.medecin_id
        rdv.date_rdv = dispo.date
        rdv.heure_rdv = dispo.heure_debut
        rdv.statut = EN_ATTENTE  # le médecin doit reconfirmer

    rdv.motif = data.get("motif", rdv.motif)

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

    _liberer(rdv)
    rdv.statut = ANNULE
    db.session.commit()

    return jsonify({"message": "Appointment cancelled"}), 200


# PUT : le médecin confirme ou termine un de ses rendez-vous
@rendezvous_bp.route("/<int:id>/statut", methods=["PUT"])
@login_required("medecin")
def update_statut(id):
    rdv = db.session.get(RendezVous, id)

    if rdv is None or rdv.medecin_id != g.user.id_utilisateur:
        return jsonify({"message": "Appointment not found"}), 404

    statut = (request.get_json(silent=True) or {}).get("statut")

    if statut not in (CONFIRME, TERMINE):
        return jsonify({"message": f"Allowed status: {CONFIRME} or {TERMINE}"}), 400

    if rdv.statut == ANNULE:
        return jsonify({"message": "This appointment is cancelled"}), 409

    rdv.statut = statut

    if statut == TERMINE and rdv.patient.dossier:
        rdv.patient.dossier.date_derniere_visite = rdv.date_rdv

    db.session.commit()

    return jsonify({"message": f"Appointment {statut.lower()}"}), 200