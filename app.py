import click
from flask import Flask
from config import db, Config
from models import AdminGeneral, Utilisateur, mettre_a_jour_schema
from routes.auth import auth_bp
from routes.patient_routes import patient_bp
from routes.medecin_routes import medecin_bp, dossier_bp
from routes.rendezvous_routes import rendezvous_bp
from routes.admin_routes import admin_bp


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
        mettre_a_jour_schema()

    @app.route("/")
    def home():
        return "MediClinic API is running: Flask connected to SQL Server!"

    # Création du premier administrateur général :
    #   flask --app app creer-admin
    @app.cli.command("creer-admin")
    @click.option("--login", prompt=True)
    @click.option("--mot-de-passe", prompt=True, hide_input=True, confirmation_prompt=True)
    def creer_admin(login, mot_de_passe):
        if Utilisateur.query.filter_by(login=login).first():
            click.echo("This login already exists.")
            return

        admin = AdminGeneral(nom="Admin", prenom="General", login=login)
        admin.definir_mot_de_passe(mot_de_passe)
        db.session.add(admin)
        db.session.commit()
        click.echo("General administrator created.")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
