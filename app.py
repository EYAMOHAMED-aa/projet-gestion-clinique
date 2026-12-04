import click
from flask import Flask
from config import db, Config
from models import AdminGeneral, Utilisateur
from auth import auth_bp
from patient_routes import patient_bp
from medecin_routes import medecin_bp, dossier_bp
from rendezvous_routes import rendezvous_bp
from admin_routes import admin_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)

    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(patient_bp, url_prefix="/patients")
    app.register_blueprint(medecin_bp, url_prefix="/medecins")
    app.register_blueprint(dossier_bp, url_prefix="/dossiers")
    app.register_blueprint(rendezvous_bp, url_prefix="/rendezvous")
    app.register_blueprint(admin_bp, url_prefix="/admin")

    with app.app_context():
        db.create_all()

    @app.route("/")
    def home():
        return "Connexion Flask avec SQL Server réussie !"

    # Création du premier administrateur général :
    #   flask --app app creer-admin
    @app.cli.command("creer-admin")
    @click.option("--login", prompt=True)
    @click.option("--mot-de-passe", prompt=True, hide_input=True, confirmation_prompt=True)
    def creer_admin(login, mot_de_passe):
        if Utilisateur.query.filter_by(login=login).first():
            click.echo("Ce login existe déjà.")
            return

        admin = AdminGeneral(nom="Admin", prenom="Général", login=login)
        admin.definir_mot_de_passe(mot_de_passe)
        db.session.add(admin)
        db.session.commit()
        click.echo("Administrateur général créé.")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)