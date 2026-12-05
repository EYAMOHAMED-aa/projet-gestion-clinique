from flask import Blueprint, request, jsonify, g
from config import db
from models import Patient, Medecin, RendezVous
from routes.auth import login_required

patient_bp = Blueprint("patient", __name__)


# GET : afficher les patients (admin : tous ; sous-admin : ceux de son service)
@patient_bp.route("/", methods=["GET"])
@login_required("admin", "sousadmin")
def get_patients():
    query = Patient.query

    if g.user.role == "sousadmin":
        ids = (
            db.session.query(RendezVous.patient_id)
            .join(Medecin, RendezVous.medecin_id == Medecin.id_utilisateur)
            .filter(Medecin.service_id == g.user.service_id)
        )
        query = query.filter(Patient.id_utilisateur.in_(ids))

    return jsonify([p.to_dict() for p in query.all()]), 200


# GET : afficher un patient
@patient_bp.route("/<int:id>", methods=["GET"])
@login_required()
def get_patient(id):
    if g.user.role == "patient" and g.user.id_utilisateur != id:
        return jsonify({"message": "Access denied"}), 403

    patient = db.session.get(Patient, id)

    if patient is None:
        return jsonify({"message": "Patient not found"}), 404

    return jsonify(patient.to_dict()), 200


# PUT : modifier un patient (le patient lui-même ou l'admin)
@patient_bp.route("/<int:id>", methods=["PUT"])
@login_required("admin", "patient")
def update_patient(id):
    if g.user.role == "patient" and g.user.id_utilisateur != id:
        return jsonify({"message": "Access denied"}), 403

    patient = db.session.get(Patient, id)

    if patient is None:
        return jsonify({"message": "Patient not found"}), 404

    data = request.get_json(silent=True) or {}

    patient.nom = data.get("nom", patient.nom)
    patient.prenom = data.get("prenom", patient.prenom)
    patient.telephone = data.get("telephone", patient.telephone)
    patient.adresse = data.get("adresse", patient.adresse)
    patient.age = data.get("age", patient.age)
    patient.antecedents = data.get("antecedents", patient.antecedents)

    if data.get("mot_de_passe"):
        patient.definir_mot_de_passe(data["mot_de_passe"])

    db.session.commit()

    return jsonify({"message": "Patient updated"}), 200


# DELETE : supprimer un patient (admin)
@patient_bp.route("/<int:id>", methods=["DELETE"])
@login_required("admin")
def delete_patient(id):
    patient = db.session.get(Patient, id)

    if patient is None:
        return jsonify({"message": "Patient not found"}), 404

    # Libérer les créneaux réservés avant de supprimer ses rendez-vous
    for rdv in patient.rendez_vous:
        if rdv.disponibilite:
            rdv.disponibilite.est_libre = True

    db.session.delete(patient)
    db.session.commit()

    return jsonify({"message": "Patient deleted"}), 200


# GET : consulter l'historique médical (le patient lui-même ou un médecin)
@patient_bp.route("/<int:id>/historique", methods=["GET"])
@login_required("patient", "medecin")
def get_historique(id):
    if g.user.role == "patient" and g.user.id_utilisateur != id:
        return jsonify({"message": "Access denied"}), 403

    patient = db.session.get(Patient, id)

    if patient is None:
        return jsonify({"message": "Patient not found"}), 404

    return jsonify({
        "patient": patient.to_dict(),
        "dossier": patient.dossier.to_dict() if patient.dossier else None,
    }), 200