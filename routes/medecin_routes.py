from datetime import date, time
from flask import Blueprint, request, jsonify, g
from config import db
from models import (
    Medecin, Service, Utilisateur, Patient, Disponibilite,
    DossierMedical, Observation,
)
from auth import login_required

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

    return jsonify([m.to_dict() for m in query.all()]), 200


@medecin_bp.route("/<int:id>", methods=["GET"])
@login_required()
def get_medecin(id):
    medecin = db.session.get(Medecin, id)

    if medecin is None:
        return jsonify({"message": "Médecin introuvable"}), 404

    return jsonify(medecin.to_dict()), 200


# POST : ajouter un médecin
@medecin_bp.route("/", methods=["POST"])
@login_required("admin", "sousadmin")
def add_medecin():
    data = request.get_json(silent=True) or {}

    for champ in ("nom", "prenom", "login", "mot_de_passe"):
        if not data.get(champ):
            return jsonify({"message": f"Champ obligatoire : {champ}"}), 400

    service_id = g.user.service_id if g.user.role == "sousadmin" else data.get("service_id")

    if service_id is None or db.session.get(Service, service_id) is None:
        return jsonify({"message": "Service introuvable"}), 404

    if Utilisateur.query.filter_by(login=data["login"]).first():
        return jsonify({"message": "Ce login existe déjà"}), 409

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

    return jsonify({"message": "Médecin ajouté", "id": medecin.id_utilisateur}), 201


# PUT : modifier un médecin
@medecin_bp.route("/<int:id>", methods=["PUT"])
@login_required("admin", "sousadmin")
def update_medecin(id):
    medecin = db.session.get(Medecin, id)

    if medecin is None:
        return jsonify({"message": "Médecin introuvable"}), 404

    if not _peut_gerer(g.user, medecin):
        return jsonify({"message": "Accès refusé"}), 403

    data = request.get_json(silent=True) or {}

    medecin.nom = data.get("nom", medecin.nom)
    medecin.prenom = data.get("prenom", medecin.prenom)
    medecin.telephone = data.get("telephone", medecin.telephone)
    medecin.specialite = data.get("specialite", medecin.specialite)

    # Seul l'admin peut changer un médecin de service
    if g.user.role == "admin" and "service_id" in data:
        if db.session.get(Service, data["service_id"]) is None:
            return jsonify({"message": "Service introuvable"}), 404
        medecin.service_id = data["service_id"]

    if data.get("mot_de_passe"):
        medecin.definir_mot_de_passe(data["mot_de_passe"])

    db.session.commit()

    return jsonify({"message": "Médecin modifié"}), 200


# DELETE : supprimer un médecin
@medecin_bp.route("/<int:id>", methods=["DELETE"])
@login_required("admin", "sousadmin")
def delete_medecin(id):
    medecin = db.session.get(Medecin, id)

    if medecin is None:
        return jsonify({"message": "Médecin introuvable"}), 404

    if not _peut_gerer(g.user, medecin):
        return jsonify({"message": "Accès refusé"}), 403

    # On conserve l'historique : pas de suppression s'il a des RDV ou des observations
    if medecin.rendez_vous or Observation.query.filter_by(medecin_id=id).first():
        return jsonify({
            "message": "Suppression impossible : ce médecin a des rendez-vous ou des observations"
        }), 409

    db.session.delete(medecin)
    db.session.commit()

    return jsonify({"message": "Médecin supprimé"}), 200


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


# GET : disponibilités d'un médecin (?libre=true pour ne voir que les créneaux libres)
@medecin_bp.route("/<int:id>/disponibilites", methods=["GET"])
@login_required()
def get_disponibilites(id):
    if db.session.get(Medecin, id) is None:
        return jsonify({"message": "Médecin introuvable"}), 404

    query = Disponibilite.query.filter_by(medecin_id=id)

    if request.args.get("libre", "").lower() == "true":
        query = query.filter_by(est_libre=True)

    dispos = query.order_by(Disponibilite.date, Disponibilite.heure_debut).all()

    return jsonify([d.to_dict() for d in dispos]), 200


# POST : le médecin ajoute un créneau à son calendrier
@medecin_bp.route("/moi/disponibilites", methods=["POST"])
@login_required("medecin")
def add_disponibilite():
    creneau = _lire_creneau(request.get_json(silent=True) or {})

    if creneau is None:
        return jsonify({
            "message": "date (AAAA-MM-JJ), heure_debut et heure_fin (HH:MM) valides requis"
        }), 400

    jour, debut, fin = creneau

    dispo = Disponibilite(
        medecin_id=g.user.id_utilisateur,
        date=jour, heure_debut=debut, heure_fin=fin, est_libre=True,
    )

    db.session.add(dispo)
    db.session.commit()

    return jsonify({"message": "Disponibilité ajoutée", "id": dispo.id_dispo}), 201


# PUT : modifier un créneau (uniquement s'il n'est pas réservé)
@medecin_bp.route("/moi/disponibilites/<int:dispo_id>", methods=["PUT"])
@login_required("medecin")
def update_disponibilite(dispo_id):
    dispo = db.session.get(Disponibilite, dispo_id)

    if dispo is None or dispo.medecin_id != g.user.id_utilisateur:
        return jsonify({"message": "Disponibilité introuvable"}), 404

    if not dispo.est_libre:
        return jsonify({"message": "Créneau déjà réservé"}), 409

    data = request.get_json(silent=True) or {}
    fusion = {
        "date": dispo.date.isoformat(),
        "heure_debut": dispo.heure_debut.isoformat(),
        "heure_fin": dispo.heure_fin.isoformat(),
    }
    fusion.update({k: data[k] for k in fusion if k in data})

    creneau = _lire_creneau(fusion)

    if creneau is None:
        return jsonify({"message": "Données de créneau invalides"}), 400

    dispo.date, dispo.heure_debut, dispo.heure_fin = creneau
    db.session.commit()

    return jsonify({"message": "Disponibilité modifiée"}), 200


# DELETE : supprimer un créneau (uniquement s'il n'est pas réservé)
@medecin_bp.route("/moi/disponibilites/<int:dispo_id>", methods=["DELETE"])
@login_required("medecin")
def delete_disponibilite(dispo_id):
    dispo = db.session.get(Disponibilite, dispo_id)

    if dispo is None or dispo.medecin_id != g.user.id_utilisateur:
        return jsonify({"message": "Disponibilité introuvable"}), 404

    if not dispo.est_libre:
        return jsonify({"message": "Créneau déjà réservé"}), 409

    db.session.delete(dispo)
    db.session.commit()

    return jsonify({"message": "Disponibilité supprimée"}), 200


# ======================================================================
# Dossiers médicaux (médecin)
# ======================================================================

# GET : consulter le dossier d'un patient
@dossier_bp.route("/<int:patient_id>", methods=["GET"])
@login_required("medecin")
def get_dossier(patient_id):
    patient = db.session.get(Patient, patient_id)

    if patient is None or patient.dossier is None:
        return jsonify({"message": "Dossier introuvable"}), 404

    return jsonify(patient.dossier.to_dict()), 200


# POST : ajouter une observation et un traitement
@dossier_bp.route("/<int:patient_id>/observations", methods=["POST"])
@login_required("medecin")
def add_observation(patient_id):
    patient = db.session.get(Patient, patient_id)

    if patient is None:
        return jsonify({"message": "Patient introuvable"}), 404

    data = request.get_json(silent=True) or {}

    if not data.get("observations"):
        return jsonify({"message": "Le champ 'observations' est obligatoire"}), 400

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

    return jsonify({"message": "Observation ajoutée", "id": observation.id_observation}), 201


# PUT : modifier une observation (uniquement par son auteur)
@dossier_bp.route("/observations/<int:id>", methods=["PUT"])
@login_required("medecin")
def update_observation(id):
    observation = db.session.get(Observation, id)

    if observation is None:
        return jsonify({"message": "Observation introuvable"}), 404

    if observation.medecin_id != g.user.id_utilisateur:
        return jsonify({"message": "Seul l'auteur peut modifier cette observation"}), 403

    data = request.get_json(silent=True) or {}
    observation.observations = data.get("observations", observation.observations)
    observation.traitement = data.get("traitement", observation.traitement)

    db.session.commit()

    return jsonify({"message": "Observation modifiée"}), 200