from io import BytesIO
from flask import Blueprint, request, jsonify, g, send_file
from config import db
from models import (
    Service, SousAdmin, Utilisateur, Patient, Medecin, RendezVous, Rapport,
)
from auth import login_required

admin_bp = Blueprint("admin", __name__)


# ======================================================================
# Gérer les services (admin général)
# ======================================================================

@admin_bp.route("/services", methods=["GET"])
@login_required("admin", "sousadmin")
def get_services():
    if g.user.role == "sousadmin":
        service = db.session.get(Service, g.user.service_id) if g.user.service_id else None
        return jsonify([service.to_dict()] if service else []), 200

    return jsonify([s.to_dict() for s in Service.query.all()]), 200


@admin_bp.route("/services", methods=["POST"])
@login_required("admin")
def add_service():
    data = request.get_json(silent=True) or {}

    if not data.get("nom"):
        return jsonify({"message": "Le nom du service est obligatoire"}), 400

    if Service.query.filter_by(nom=data["nom"]).first():
        return jsonify({"message": "Ce service existe déjà"}), 409

    service = Service(nom=data["nom"], admin_id=g.user.id_utilisateur)
    db.session.add(service)
    db.session.commit()

    return jsonify({"message": "Service ajouté", "id": service.id_service}), 201


@admin_bp.route("/services/<int:id>", methods=["PUT"])
@login_required("admin")
def update_service(id):
    service = db.session.get(Service, id)

    if service is None:
        return jsonify({"message": "Service introuvable"}), 404

    data = request.get_json(silent=True) or {}
    service.nom = data.get("nom", service.nom)
    db.session.commit()

    return jsonify({"message": "Service modifié"}), 200


@admin_bp.route("/services/<int:id>", methods=["DELETE"])
@login_required("admin")
def delete_service(id):
    service = db.session.get(Service, id)

    if service is None:
        return jsonify({"message": "Service introuvable"}), 404

    if service.medecins or service.sous_admin:
        return jsonify({
            "message": "Suppression impossible : le service contient des médecins ou un sous-admin"
        }), 409

    db.session.delete(service)
    db.session.commit()

    return jsonify({"message": "Service supprimé"}), 200


# ======================================================================
# Gérer les sous-admins (admin général)
# ======================================================================

@admin_bp.route("/sous-admins", methods=["GET"])
@login_required("admin")
def get_sous_admins():
    return jsonify([s.to_dict() for s in SousAdmin.query.all()]), 200


@admin_bp.route("/sous-admins", methods=["POST"])
@login_required("admin")
def add_sous_admin():
    data = request.get_json(silent=True) or {}

    for champ in ("nom", "prenom", "login", "mot_de_passe", "service_id"):
        if not data.get(champ):
            return jsonify({"message": f"Champ obligatoire : {champ}"}), 400

    service = db.session.get(Service, data["service_id"])

    if service is None:
        return jsonify({"message": "Service introuvable"}), 404

    if service.sous_admin is not None:
        return jsonify({"message": "Ce service a déjà un sous-admin"}), 409

    if Utilisateur.query.filter_by(login=data["login"]).first():
        return jsonify({"message": "Ce login existe déjà"}), 409

    sous_admin = SousAdmin(
        nom=data["nom"],
        prenom=data["prenom"],
        telephone=data.get("telephone"),
        login=data["login"],
        admin_id=g.user.id_utilisateur,
        service_id=service.id_service,
    )
    sous_admin.definir_mot_de_passe(data["mot_de_passe"])

    db.session.add(sous_admin)
    db.session.commit()

    return jsonify({"message": "Sous-admin ajouté", "id": sous_admin.id_utilisateur}), 201


@admin_bp.route("/sous-admins/<int:id>", methods=["PUT"])
@login_required("admin")
def update_sous_admin(id):
    sous_admin = db.session.get(SousAdmin, id)

    if sous_admin is None:
        return jsonify({"message": "Sous-admin introuvable"}), 404

    data = request.get_json(silent=True) or {}

    if "service_id" in data and data["service_id"] != sous_admin.service_id:
        service = db.session.get(Service, data["service_id"])
        if service is None:
            return jsonify({"message": "Service introuvable"}), 404
        if service.sous_admin is not None:
            return jsonify({"message": "Ce service a déjà un sous-admin"}), 409
        sous_admin.service_id = service.id_service

    sous_admin.nom = data.get("nom", sous_admin.nom)
    sous_admin.prenom = data.get("prenom", sous_admin.prenom)
    sous_admin.telephone = data.get("telephone", sous_admin.telephone)

    if data.get("mot_de_passe"):
        sous_admin.definir_mot_de_passe(data["mot_de_passe"])

    db.session.commit()

    return jsonify({"message": "Sous-admin modifié"}), 200


@admin_bp.route("/sous-admins/<int:id>", methods=["DELETE"])
@login_required("admin")
def delete_sous_admin(id):
    sous_admin = db.session.get(SousAdmin, id)

    if sous_admin is None:
        return jsonify({"message": "Sous-admin introuvable"}), 404

    # Les rapports déjà générés restent consultables
    Rapport.query.filter_by(genere_par=id).update({"genere_par": None})

    db.session.delete(sous_admin)
    db.session.commit()

    return jsonify({"message": "Sous-admin supprimé"}), 200


# ======================================================================
# Rapports (+ export PDF / Excel)
# ======================================================================

def _construire_rapport(service=None):
    """Calcule et enregistre un rapport (global si service est None)."""
    medecins = Medecin.query
    rdvs = RendezVous.query

    if service is not None:
        medecins = medecins.filter(Medecin.service_id == service.id_service)
        ids_medecins = [m.id_utilisateur for m in medecins.all()]
        rdvs = rdvs.filter(RendezVous.medecin_id.in_(ids_medecins))
        nb_patients = len({r.patient_id for r in rdvs.all()})
        portee = f"Service : {service.nom}"
    else:
        nb_patients = Patient.query.count()
        portee = "Clinique (global)"

    liste_rdv = rdvs.all()
    specialites = sorted({r.medecin.specialite for r in liste_rdv if r.medecin.specialite})

    rapport = Rapport(
        portee=portee,
        nb_patients=nb_patients,
        nb_medecins=medecins.count(),
        nb_rdv=len(liste_rdv),
        specialites_sollicitees=", ".join(specialites),
        genere_par=g.user.id_utilisateur,
    )
    db.session.add(rapport)
    db.session.commit()

    return rapport


def _exporter(rapport, fmt):
    """Exporter PDF / Excel (extension du cas « Générer le rapport »)."""
    lignes = [
        ("Portée", rapport.portee),
        ("Date de génération", rapport.date_generation.strftime("%d/%m/%Y %H:%M")),
        ("Nombre de patients", rapport.nb_patients),
        ("Nombre de médecins", rapport.nb_medecins),
        ("Nombre de rendez-vous", rapport.nb_rdv),
        ("Spécialités sollicitées", rapport.specialites_sollicitees or "-"),
    ]
    buffer = BytesIO()

    if fmt == "xlsx":
        try:
            from openpyxl import Workbook
        except ImportError:
            return jsonify({"message": "Installez openpyxl : pip install openpyxl"}), 501

        wb = Workbook()
        ws = wb.active
        ws.title = "Rapport"
        for ligne in lignes:
            ws.append(list(ligne))
        ws.column_dimensions["A"].width = 28
        ws.column_dimensions["B"].width = 50
        wb.save(buffer)
        mimetype = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        nom = f"rapport_{rapport.id_rapport}.xlsx"
    else:
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas
        except ImportError:
            return jsonify({"message": "Installez reportlab : pip install reportlab"}), 501

        pdf = canvas.Canvas(buffer, pagesize=A4)
        pdf.setFont("Helvetica-Bold", 16)
        pdf.drawString(50, 790, "Rapport - Gestion de la clinique")
        pdf.setFont("Helvetica", 12)
        y = 750
        for libelle, valeur in lignes:
            pdf.drawString(50, y, f"{libelle} : {valeur}")
            y -= 24
        pdf.save()
        mimetype = "application/pdf"
        nom = f"rapport_{rapport.id_rapport}.pdf"

    buffer.seek(0)
    return send_file(buffer, mimetype=mimetype, as_attachment=True, download_name=nom)


def _repondre(rapport):
    fmt = request.args.get("format", "json").lower()

    if fmt in ("pdf", "xlsx"):
        return _exporter(rapport, fmt)

    return jsonify(rapport.to_dict()), 200


# Rapport global de la clinique (admin) : ?format=json|pdf|xlsx
@admin_bp.route("/rapports/global", methods=["GET"])
@login_required("admin")
def rapport_global():
    return _repondre(_construire_rapport())


# Rapport d'un service (sous-admin : son service ; admin : ?service_id=)
@admin_bp.route("/rapports/service", methods=["GET"])
@login_required("admin", "sousadmin")
def rapport_service():
    if g.user.role == "sousadmin":
        service_id = g.user.service_id
    else:
        service_id = request.args.get("service_id", type=int)

    service = db.session.get(Service, service_id) if service_id else None

    if service is None:
        return jsonify({"message": "Service introuvable (paramètre service_id requis pour l'admin)"}), 404

    return _repondre(_construire_rapport(service))