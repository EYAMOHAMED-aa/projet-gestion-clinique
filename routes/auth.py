from functools import wraps
from flask import Blueprint, request, jsonify, session, g
from config import db
from models import Utilisateur, Patient, DossierMedical

auth_bp = Blueprint("auth", __name__)


def login_required(*roles):
    """
    Exige une authentification préalable (remarque du diagramme de cas d'utilisation).
    Utilisation : @login_required()                 -> tout utilisateur connecté
                  @login_required("admin", "medecin") -> uniquement ces rôles
    Rôles : admin, sousadmin, medecin, patient
    """
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            user_id = session.get("user_id")
            user = db.session.get(Utilisateur, user_id) if user_id else None

            if user is None:
                return jsonify({"message": "Authentication required"}), 401

            if roles and user.role not in roles:
                return jsonify({"message": "Access denied"}), 403

            g.user = user
            return f(*args, **kwargs)
        return wrapper
    return decorator


# Créer un compte (patient)
@auth_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}

    for champ in ("nom", "prenom", "login", "mot_de_passe"):
        if not data.get(champ):
            return jsonify({"message": f"Required field: {champ}"}), 400

    if len(data["mot_de_passe"]) < 8:
        return jsonify({"message": "Password: 8 characters minimum"}), 400

    if Utilisateur.query.filter_by(login=data["login"]).first():
        return jsonify({"message": "This login already exists"}), 409

    patient = Patient(
        nom=data["nom"],
        prenom=data["prenom"],
        telephone=data.get("telephone"),
        login=data["login"],
        age=data.get("age"),
        adresse=data.get("adresse"),
        antecedents=data.get("antecedents"),
    )
    patient.definir_mot_de_passe(data["mot_de_passe"])
    patient.dossier = DossierMedical()  # un dossier médical est créé avec le compte

    db.session.add(patient)
    db.session.commit()

    return jsonify({"message": "Account created", "id": patient.id_utilisateur}), 201


@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}

    user = Utilisateur.query.filter_by(login=data.get("login")).first()

    if user is None or not user.verifier_mot_de_passe(data.get("mot_de_passe", "")):
        return jsonify({"message": "Incorrect login or password"}), 401

    session.clear()
    session["user_id"] = user.id_utilisateur

    return jsonify({"message": "Logged in", "id": user.id_utilisateur, "role": user.role}), 200


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logged out"}), 200


@auth_bp.route("/me", methods=["GET"])
@login_required()
def me():
    return jsonify(g.user.to_dict()), 200