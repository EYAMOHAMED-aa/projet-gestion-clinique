from datetime import date, datetime, time
from flask import Blueprint, request, jsonify, g
from config import db
from models import (
    Medecin, Service, Utilisateur, Patient, Disponibilite,
    DossierMedical, Observation, RendezVous, SignatureMedecin,
)
from routes.auth import login_required
from scheduling import plages_libres, prochain_creneau, signature_valide

medecin_bp = Blueprint("medecin", __name__)
dossier_bp = Blueprint("dossier", __name__)


def _peut_gerer(user, medecin):
    """L'admin gère tous les médecins ; le sous-admin ceux de son service."""
    return user.role == "admin" or (
        user.role == "sousadmin" and user.service_id == medecin.service_id
    )


# ======================================================================
# Gestion des médecins (sous-admin / admin)
# ======================================================================

# GET : afficher les médecins (filtres : ?service_id= & ?specialite=)
@medecin_bp.route("/", methods=["GET"])
@login_required()
def get_medecins():
    query = Medecin.query

    if g.user.role == "sousadmin":
        query = query.filter(Medecin.service_id == g.user.service_id)
    elif request.args.get("service_id"):
        query = query.filter(Medecin.service_id == request.args.get("service_id", type=int))

    if request.args.get("specialite"):
        query = query.filter(Medecin.specialite == request.args["specialite"])

    medecins = query.all()

    # ?disponible=true : only doctors who still have free time in an availability window
    if request.args.get("disponible", "").lower() == "true":
        medecins = [m for m in medecins if plages_libres(m.id_utilisateur)]

    resultats = [m.to_dict() for m in medecins]

    # ?prochain=true : add the next free start time of each doctor
    if request.args.get("prochain", "").lower() == "true":
        for d in resultats:
            d["prochain_creneau"] = prochain_creneau(d["id"])

    return jsonify(resultats), 200


@medecin_bp.route("/<int:id>", methods=["GET"])
@login_required()
def get_medecin(id):
    medecin = db.session.get(Medecin, id)

    if medecin is None:
        return jsonify({"message": "Doctor not found"}), 404

    return jsonify(medecin.to_dict()), 200


# POST : ajouter un médecin
@medecin_bp.route("/", methods=["POST"])
@login_required("admin", "sousadmin")
def add_medecin():
    data = request.get_json(silent=True) or {}

    for champ in ("nom", "prenom", "login", "mot_de_passe"):
        if not data.get(champ):
            return jsonify({"message": f"Required field: {champ}"}), 400

    service_id = g.user.service_id if g.user.role == "sousadmin" else data.get("service_id")

    if service_id is None or db.session.get(Service, service_id) is None:
        return jsonify({"message": "Service not found"}), 404

    if Utilisateur.query.filter_by(login=data["login"]).first():
        return jsonify({"message": "This login already exists"}), 409

    medecin = Medecin(
        nom=data["nom"],
        prenom=data["prenom"],
        telephone=data.get("telephone"),
        login=data["login"],
        specialite=data.get("specialite"),
        service_id=service_id,
    )
    medecin.definir_mot_de_passe(data["mot_de_passe"])

    db.session.add(medecin)
    db.session.commit()

    return jsonify({"message": "Doctor added", "id": medecin.id_utilisateur}), 201


# PUT : modifier un médecin
@medecin_bp.route("/<int:id>", methods=["PUT"])
@login_required("admin", "sousadmin")
def update_medecin(id):
    medecin = db.session.get(Medecin, id)

    if medecin is None:
        return jsonify({"message": "Doctor not found"}), 404

    if not _peut_gerer(g.user, medecin):
        return jsonify({"message": "Access denied"}), 403

    data = request.get_json(silent=True) or {}

    medecin.nom = data.get("nom", medecin.nom)
    medecin.prenom = data.get("prenom", medecin.prenom)
    medecin.telephone = data.get("telephone", medecin.telephone)
    medecin.specialite = data.get("specialite", medecin.specialite)

    # Seul l'admin peut changer un médecin de service
    if g.user.role == "admin" and "service_id" in data:
        if db.session.get(Service, data["service_id"]) is None:
            return jsonify({"message": "Service not found"}), 404
        medecin.service_id = data["service_id"]

    if data.get("mot_de_passe"):
        medecin.definir_mot_de_passe(data["mot_de_passe"])

    db.session.commit()

    return jsonify({"message": "Doctor updated"}), 200


# DELETE : supprimer un médecin
@medecin_bp.route("/<int:id>", methods=["DELETE"])
@login_required("admin", "sousadmin")
def delete_medecin(id):
    medecin = db.session.get(Medecin, id)

    if medecin is None:
        return jsonify({"message": "Doctor not found"}), 404

    if not _peut_gerer(g.user, medecin):
        return jsonify({"message": "Access denied"}), 403

    # On conserve l'historique : pas de suppression s'il a des RDV ou des observations
    if medecin.rendez_vous or Observation.query.filter_by(medecin_id=id).first():
        return jsonify({
            "message": "Cannot delete: this doctor has appointments or observations"
        }), 409

    db.session.delete(medecin)
    db.session.commit()

    return jsonify({"message": "Doctor deleted"}), 200


# ======================================================================
# Calendrier de disponibilités
# ======================================================================

def _lire_creneau(data):
    """Retourne (date, heure_debut, heure_fin) ou None si les données sont invalides."""
    try:
        jour = date.fromisoformat(data["date"])
        debut = time.fromisoformat(data["heure_debut"])
        fin = time.fromisoformat(data["heure_fin"])
    except (KeyError, ValueError, TypeError):
        return None

    if debut >= fin:
        return None

    return jour, debut, fin


def _chevauche(medecin_id, jour, debut, fin, ignorer_id=None):
    """Another availability window of this doctor overlapping [debut, fin) that day."""
    requete = Disponibilite.query.filter(
        Disponibilite.medecin_id == medecin_id,
        Disponibilite.date == jour,
        Disponibilite.heure_debut < fin,
        Disponibilite.heure_fin > debut,
    )
    if ignorer_id is not None:
        requete = requete.filter(Disponibilite.id_dispo != ignorer_id)
    return requete.first()


def _rdv_dans_fenetre(dispo):
    """Number of active appointments lying inside an availability window."""
    return RendezVous.query.filter(
        RendezVous.medecin_id == dispo.medecin_id,
        RendezVous.date_rdv == dispo.date,
        RendezVous.statut != "Cancelled",
        RendezVous.heure_rdv >= dispo.heure_debut,
        RendezVous.heure_rdv < dispo.heure_fin,
    ).count()


# GET : plages d'heures de début encore réservables d'un médecin (fenêtres - RDV - passé)
@medecin_bp.route("/<int:id>/creneaux-libres", methods=["GET"])
@login_required()
def get_creneaux_libres(id):
    if db.session.get(Medecin, id) is None:
        return jsonify({"message": "Doctor not found"}), 404

    return jsonify(plages_libres(id)), 200


# GET : fenêtres de disponibilité d'un médecin (?libre=true : seulement celles encore réservables)
@medecin_bp.route("/<int:id>/disponibilites", methods=["GET"])
@login_required()
def get_disponibilites(id):
    if db.session.get(Medecin, id) is None:
        return jsonify({"message": "Doctor not found"}), 404

    query = Disponibilite.query.filter_by(medecin_id=id)

    dispos = query.order_by(Disponibilite.date, Disponibilite.heure_debut).all()

    if request.args.get("libre", "").lower() == "true":
        ouvertes = {p["dispo_id"] for p in plages_libres(id)}
        dispos = [d for d in dispos if d.id_dispo in ouvertes]

    return jsonify([d.to_dict() for d in dispos]), 200


# POST : le médecin ajoute un créneau à son calendrier
@medecin_bp.route("/moi/disponibilites", methods=["POST"])
@login_required("medecin")
def add_disponibilite():
    creneau = _lire_creneau(request.get_json(silent=True) or {})

    if creneau is None:
        return jsonify({
            "message": "Valid date (YYYY-MM-DD), heure_debut and heure_fin (HH:MM) required"
        }), 400

    jour, debut, fin = creneau

    if datetime.combine(jour, fin) <= datetime.now():
        return jsonify({"message": "This availability window is already over"}), 400

    if _chevauche(g.user.id_utilisateur, jour, debut, fin):
        return jsonify({"message": "This window overlaps one of your existing windows"}), 409

    dispo = Disponibilite(
        medecin_id=g.user.id_utilisateur,
        date=jour, heure_debut=debut, heure_fin=fin, est_libre=True,
    )

    db.session.add(dispo)
    db.session.commit()

    return jsonify({"message": "Availability added", "id": dispo.id_dispo}), 201


# PUT : modifier une fenêtre (uniquement si aucun rendez-vous n'y est pris)
@medecin_bp.route("/moi/disponibilites/<int:dispo_id>", methods=["PUT"])
@login_required("medecin")
def update_disponibilite(dispo_id):
    dispo = db.session.get(Disponibilite, dispo_id)

    if dispo is None or dispo.medecin_id != g.user.id_utilisateur:
        return jsonify({"message": "Availability not found"}), 404

    if _rdv_dans_fenetre(dispo):
        return jsonify({"message": "Appointments are already booked in this window"}), 409

    data = request.get_json(silent=True) or {}
    fusion = {
        "date": dispo.date.isoformat(),
        "heure_debut": dispo.heure_debut.isoformat(),
        "heure_fin": dispo.heure_fin.isoformat(),
    }
    fusion.update({k: data[k] for k in fusion if k in data})

    creneau = _lire_creneau(fusion)

    if creneau is None:
        return jsonify({"message": "Invalid time slot data"}), 400

    if _chevauche(g.user.id_utilisateur, creneau[0], creneau[1], creneau[2], dispo.id_dispo):
        return jsonify({"message": "This window overlaps one of your existing windows"}), 409

    dispo.date, dispo.heure_debut, dispo.heure_fin = creneau
    db.session.commit()

    return jsonify({"message": "Availability updated"}), 200


# DELETE : supprimer une fenêtre (uniquement si aucun rendez-vous n'y est pris)
@medecin_bp.route("/moi/disponibilites/<int:dispo_id>", methods=["DELETE"])
@login_required("medecin")
def delete_disponibilite(dispo_id):
    dispo = db.session.get(Disponibilite, dispo_id)

    if dispo is None or dispo.medecin_id != g.user.id_utilisateur:
        return jsonify({"message": "Availability not found"}), 404

    if _rdv_dans_fenetre(dispo):
        return jsonify({"message": "Appointments are already booked in this window"}), 409

    db.session.delete(dispo)
    db.session.commit()

    return jsonify({"message": "Availability deleted"}), 200


# ======================================================================
# Signature du médecin (importée une fois, réutilisée dans les rapports)
# ======================================================================

@medecin_bp.route("/moi/signature", methods=["GET"])
@login_required("medecin")
def get_signature():
    signature = db.session.get(SignatureMedecin, g.user.id_utilisateur)

    return jsonify({"signature": signature.image if signature else None}), 200


@medecin_bp.route("/moi/signature", methods=["PUT"])
@login_required("medecin")
def set_signature():
    image = (request.get_json(silent=True) or {}).get("signature")

    if not signature_valide(image):
        return jsonify({"message": "The signature must be a PNG or JPEG image (500 KB max)"}), 400

    signature = db.session.get(SignatureMedecin, g.user.id_utilisateur)
    if signature:
        signature.image = image
    else:
        db.session.add(SignatureMedecin(medecin_id=g.user.id_utilisateur, image=image))
    db.session.commit()

    return jsonify({"message": "Signature saved"}), 200


# ======================================================================
# Dossiers médicaux (médecin)
# ======================================================================

# GET : consulter le dossier d'un patient
@dossier_bp.route("/<int:patient_id>", methods=["GET"])
@login_required("medecin")
def get_dossier(patient_id):
    patient = db.session.get(Patient, patient_id)

    if patient is None:
        return jsonify({"message": "Medical record not found"}), 404

    if patient.dossier is None:
        return jsonify({"id_dossier": None, "patient_id": patient_id,
                        "date_derniere_visite": None, "observations": [], "rapports": []}), 200

    return jsonify(patient.dossier.to_dict()), 200


# POST : ajouter une observation et un traitement
@dossier_bp.route("/<int:patient_id>/observations", methods=["POST"])
@login_required("medecin")
def add_observation(patient_id):
    patient = db.session.get(Patient, patient_id)

    if patient is None:
        return jsonify({"message": "Patient not found"}), 404

    data = request.get_json(silent=True) or {}

    if not data.get("observations"):
        return jsonify({"message": "The 'observations' field is required"}), 400

    if patient.dossier is None:
        patient.dossier = DossierMedical()
        db.session.flush()

    observation = Observation(
        dossier_id=patient.dossier.id_dossier,
        medecin_id=g.user.id_utilisateur,
        date=date.today(),
        observations=data["observations"],
        traitement=data.get("traitement"),
    )
    patient.dossier.date_derniere_visite = date.today()

    db.session.add(observation)
    db.session.commit()

    return jsonify({"message": "Observation added", "id": observation.id_observation}), 201


# PUT : modifier une observation (uniquement par son auteur)
@dossier_bp.route("/observations/<int:id>", methods=["PUT"])
@login_required("medecin")
def update_observation(id):
    observation = db.session.get(Observation, id)

    if observation is None:
        return jsonify({"message": "Observation not found"}), 404

    if observation.medecin_id != g.user.id_utilisateur:
        return jsonify({"message": "Only the author can edit this observation"}), 403

    data = request.get_json(silent=True) or {}
    observation.observations = data.get("observations", observation.observations)
    observation.traitement = data.get("traitement", observation.traitement)

    db.session.commit()

    return jsonify({"message": "Observation updated"}), 200