from datetime import date, datetime
from werkzeug.security import generate_password_hash, check_password_hash
from config import db


# ----------------------------------------------------------------------
# Hiérarchie des utilisateurs (héritage "joined table")
# ----------------------------------------------------------------------
class Utilisateur(db.Model):
    """Classe de base (abstraite dans le diagramme : ne pas l'instancier directement)."""
    __tablename__ = "Utilisateur"

    id_utilisateur = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), nullable=False)
    prenom = db.Column(db.String(100), nullable=False)
    telephone = db.Column(db.String(20))
    login = db.Column(db.String(80), unique=True, nullable=False)
    mot_de_passe = db.Column(db.String(255), nullable=False)  # stocké haché
    role = db.Column(db.String(20), nullable=False)

    __mapper_args__ = {"polymorphic_on": role}

    def definir_mot_de_passe(self, mot_de_passe):
        self.mot_de_passe = generate_password_hash(mot_de_passe)

    def verifier_mot_de_passe(self, mot_de_passe):
        return check_password_hash(self.mot_de_passe, mot_de_passe)

    def to_dict(self):
        return {
            "id": self.id_utilisateur,
            "nom": self.nom,
            "prenom": self.prenom,
            "telephone": self.telephone,
            "login": self.login,
            "role": self.role,
        }


class AdminGeneral(Utilisateur):
    __tablename__ = "AdminGeneral"

    id_utilisateur = db.Column(
        db.Integer, db.ForeignKey("Utilisateur.id_utilisateur"), primary_key=True
    )

    __mapper_args__ = {"polymorphic_identity": "admin"}


class SousAdmin(Utilisateur):
    __tablename__ = "SousAdmin"

    id_utilisateur = db.Column(
        db.Integer, db.ForeignKey("Utilisateur.id_utilisateur"), primary_key=True
    )
    # AdminGeneral "gère" SousAdmin
    admin_id = db.Column(db.Integer, db.ForeignKey("AdminGeneral.id_utilisateur"))
    # SousAdmin "dirige" un Service
    service_id = db.Column(db.Integer, db.ForeignKey("Service.id_service"))

    service = db.relationship("Service", back_populates="sous_admin")

    __mapper_args__ = {"polymorphic_identity": "sousadmin"}

    def to_dict(self):
        d = super().to_dict()
        d["service_id"] = self.service_id
        return d


class Medecin(Utilisateur):
    __tablename__ = "Medecin"

    id_utilisateur = db.Column(
        db.Integer, db.ForeignKey("Utilisateur.id_utilisateur"), primary_key=True
    )
    specialite = db.Column(db.String(100))
    # Medecin "appartient à" un Service
    service_id = db.Column(db.Integer, db.ForeignKey("Service.id_service"))

    service = db.relationship("Service", back_populates="medecins")
    disponibilites = db.relationship(
        "Disponibilite", back_populates="medecin", cascade="all, delete-orphan"
    )
    rendez_vous = db.relationship(
        "RendezVous", back_populates="medecin", foreign_keys="RendezVous.medecin_id"
    )

    __mapper_args__ = {"polymorphic_identity": "medecin"}

    def to_dict(self):
        d = super().to_dict()
        d["specialite"] = self.specialite
        d["service_id"] = self.service_id
        return d


class Patient(Utilisateur):
    __tablename__ = "Patient"

    id_utilisateur = db.Column(
        db.Integer, db.ForeignKey("Utilisateur.id_utilisateur"), primary_key=True
    )
    age = db.Column(db.Integer)
    adresse = db.Column(db.String(200))
    antecedents = db.Column(db.String(500))

    dossier = db.relationship(
        "DossierMedical", back_populates="patient", uselist=False,
        cascade="all, delete-orphan",
    )
    rendez_vous = db.relationship(
        "RendezVous", back_populates="patient", foreign_keys="RendezVous.patient_id",
        cascade="all, delete-orphan",
    )

    __mapper_args__ = {"polymorphic_identity": "patient"}

    def to_dict(self):
        d = super().to_dict()
        d.update({"age": self.age, "adresse": self.adresse, "antecedents": self.antecedents})
        return d


# ----------------------------------------------------------------------
# Autres classes du diagramme
# ----------------------------------------------------------------------
class Service(db.Model):
    __tablename__ = "Service"

    id_service = db.Column(db.Integer, primary_key=True)
    nom = db.Column(db.String(100), unique=True, nullable=False)
    # AdminGeneral "gère" Service
    admin_id = db.Column(db.Integer, db.ForeignKey("AdminGeneral.id_utilisateur"))

    medecins = db.relationship("Medecin", back_populates="service")
    sous_admin = db.relationship("SousAdmin", back_populates="service", uselist=False)

    def to_dict(self):
        return {
            "id_service": self.id_service,
            "nom": self.nom,
            "sous_admin_id": self.sous_admin.id_utilisateur if self.sous_admin else None,
            "nb_medecins": len(self.medecins),
        }


class Disponibilite(db.Model):
    __tablename__ = "Disponibilite"

    id_dispo = db.Column(db.Integer, primary_key=True)
    medecin_id = db.Column(
        db.Integer, db.ForeignKey("Medecin.id_utilisateur"), nullable=False
    )
    date = db.Column(db.Date, nullable=False)
    heure_debut = db.Column(db.Time, nullable=False)
    heure_fin = db.Column(db.Time, nullable=False)
    est_libre = db.Column(db.Boolean, nullable=False, default=True)

    medecin = db.relationship("Medecin", back_populates="disponibilites")
    # Une disponibilité est réservée par 0..1 rendez-vous
    rendez_vous = db.relationship("RendezVous", back_populates="disponibilite", uselist=False)

    def to_dict(self):
        return {
            "id_dispo": self.id_dispo,
            "medecin_id": self.medecin_id,
            "date": self.date.isoformat(),
            "heure_debut": self.heure_debut.isoformat(),
            "heure_fin": self.heure_fin.isoformat(),
            "est_libre": self.est_libre,
        }


class RendezVous(db.Model):
    __tablename__ = "RendezVous"

    id_rdv = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(
        db.Integer, db.ForeignKey("Patient.id_utilisateur"), nullable=False
    )
    medecin_id = db.Column(
        db.Integer, db.ForeignKey("Medecin.id_utilisateur"), nullable=False
    )
    disponibilite_id = db.Column(db.Integer, db.ForeignKey("Disponibilite.id_dispo"))
    date_rdv = db.Column(db.Date, nullable=False)
    heure_rdv = db.Column(db.Time, nullable=False)
    motif = db.Column(db.String(200))
    statut = db.Column(db.String(50), default="En attente")

    patient = db.relationship(
        "Patient", back_populates="rendez_vous", foreign_keys=[patient_id]
    )
    medecin = db.relationship(
        "Medecin", back_populates="rendez_vous", foreign_keys=[medecin_id]
    )
    disponibilite = db.relationship(
        "Disponibilite", back_populates="rendez_vous", foreign_keys=[disponibilite_id]
    )

    def to_dict(self):
        return {
            "id": self.id_rdv,
            "patient_id": self.patient_id,
            "medecin_id": self.medecin_id,
            "disponibilite_id": self.disponibilite_id,
            "date_rdv": self.date_rdv.isoformat(),
            "heure_rdv": self.heure_rdv.isoformat(),
            "motif": self.motif,
            "statut": self.statut,
        }


class DossierMedical(db.Model):
    __tablename__ = "DossierMedical"

    id_dossier = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(
        db.Integer, db.ForeignKey("Patient.id_utilisateur"), unique=True, nullable=False
    )
    date_derniere_visite = db.Column(db.Date)

    patient = db.relationship("Patient", back_populates="dossier")
    observations = db.relationship(
        "Observation", back_populates="dossier", cascade="all, delete-orphan",
        order_by="Observation.date.desc()",
    )

    def to_dict(self):
        return {
            "id_dossier": self.id_dossier,
            "patient_id": self.patient_id,
            "date_derniere_visite": (
                self.date_derniere_visite.isoformat() if self.date_derniere_visite else None
            ),
            "observations": [o.to_dict() for o in self.observations],
        }


class Observation(db.Model):
    __tablename__ = "Observation"

    id_observation = db.Column(db.Integer, primary_key=True)
    dossier_id = db.Column(
        db.Integer, db.ForeignKey("DossierMedical.id_dossier"), nullable=False
    )
    medecin_id = db.Column(
        db.Integer, db.ForeignKey("Medecin.id_utilisateur"), nullable=False
    )
    date = db.Column(db.Date, nullable=False, default=date.today)
    observations = db.Column(db.Text)
    traitement = db.Column(db.Text)

    dossier = db.relationship("DossierMedical", back_populates="observations")
    medecin = db.relationship("Medecin")

    def to_dict(self):
        return {
            "id_observation": self.id_observation,
            "date": self.date.isoformat(),
            "medecin": f"{self.medecin.prenom} {self.medecin.nom}",
            "observations": self.observations,
            "traitement": self.traitement,
        }


class Rapport(db.Model):
    __tablename__ = "Rapport"

    id_rapport = db.Column(db.Integer, primary_key=True)
    portee = db.Column(db.String(150), nullable=False)
    date_generation = db.Column(db.DateTime, nullable=False, default=datetime.now)
    nb_patients = db.Column(db.Integer, default=0)
    nb_medecins = db.Column(db.Integer, default=0)
    nb_rdv = db.Column(db.Integer, default=0)
    specialites_sollicitees = db.Column(db.String(500))
    # AdminGeneral / SousAdmin "génère" Rapport
    genere_par = db.Column(db.Integer, db.ForeignKey("Utilisateur.id_utilisateur"))

    def to_dict(self):
        return {
            "id_rapport": self.id_rapport,
            "portee": self.portee,
            "date_generation": self.date_generation.isoformat(),
            "nb_patients": self.nb_patients,
            "nb_medecins": self.nb_medecins,
            "nb_rdv": self.nb_rdv,
            "specialites_sollicitees": self.specialites_sollicitees,
        }