"""
Scheduling rules shared by the routes.

A doctor's availability is a WINDOW (e.g. 19:00 -> 23:00 on a given day).
Every appointment lasts 30 minutes, lies entirely inside a window, and two
appointments with the same doctor start at least 30 minutes apart.
"""
import re
from datetime import datetime, timedelta

from models import Disponibilite, RendezVous

DUREE = timedelta(minutes=30)
ANNULE = "Cancelled"

_SIGNATURE = re.compile(r"^data:image/(png|jpeg);base64,[A-Za-z0-9+/=]+$")


def signature_valide(valeur):
    """Only small PNG / JPEG data URLs are accepted as a signature."""
    return isinstance(valeur, str) and len(valeur) < 700_000 and bool(_SIGNATURE.match(valeur))


def _minute_suivante(moment):
    if moment.second or moment.microsecond:
        moment = moment.replace(second=0, microsecond=0) + timedelta(minutes=1)
    return moment


def plages_libres(medecin_id, jour=None):
    """
    Free START times of a doctor, as ranges: a patient may start an appointment at any
    minute between "debut" and "fin" (both included).
    Past times, booked times (+/- 30 min) and the end of each window are already removed.
    """
    maintenant = _minute_suivante(datetime.now())
    requete = Disponibilite.query.filter_by(medecin_id=medecin_id)
    if jour is not None:
        requete = requete.filter(Disponibilite.date == jour)
    else:
        requete = requete.filter(Disponibilite.date >= maintenant.date())

    rdv_par_jour = {}
    plages = []

    for fenetre in requete.order_by(Disponibilite.date, Disponibilite.heure_debut).all():
        if fenetre.date not in rdv_par_jour:
            rdvs = RendezVous.query.filter(
                RendezVous.medecin_id == medecin_id,
                RendezVous.date_rdv == fenetre.date,
                RendezVous.statut != ANNULE,
            ).all()
            rdv_par_jour[fenetre.date] = sorted(
                datetime.combine(r.date_rdv, r.heure_rdv) for r in rdvs
            )

        debut = max(datetime.combine(fenetre.date, fenetre.heure_debut), maintenant)
        fin = datetime.combine(fenetre.date, fenetre.heure_fin) - DUREE
        segments = [(debut, fin)] if debut <= fin else []

        # A new appointment may not start strictly between (rdv - 30 min) and (rdv + 30 min)
        for pris in rdv_par_jour[fenetre.date]:
            restants = []
            for a, b in segments:
                if a <= pris - DUREE:
                    restants.append((a, min(b, pris - DUREE)))
                if pris + DUREE <= b:
                    restants.append((max(a, pris + DUREE), b))
            segments = restants

        for a, b in segments:
            plages.append({
                "date": fenetre.date.isoformat(),
                "debut": a.strftime("%H:%M"),
                "fin": b.strftime("%H:%M"),
                "dispo_id": fenetre.id_dispo,
            })

    return plages


def prochain_creneau(medecin_id):
    """ISO datetime of the next free start time, or None when the doctor has no free time."""
    plages = plages_libres(medecin_id)
    if not plages:
        return None
    premiere = plages[0]
    return f"{premiere['date']}T{premiere['debut']}:00"