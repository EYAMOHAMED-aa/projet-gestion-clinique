"""
MediClinic design system: styles and purely visual components.
No business logic and no API calls here. Every dynamic value is HTML-escaped.
"""
import re
from html import escape

import pandas as pd
import streamlit as st

LOGO = (
    '<svg width="{s}" height="{s}" viewBox="0 0 48 48" fill="none" aria-hidden="true">'
    '<rect x="1" y="1" width="46" height="46" rx="14" stroke="#C6A66B" stroke-width="1.5"/>'
    '<path d="M20 11h8v9h9v8h-9v9h-8v-9h-9v-8h9z" fill="#A8C3B0" fill-opacity=".22"/>'
    '<path d="M9 25h9l3-8 6 15 3-7h9" stroke="#C6A66B" stroke-width="2.2" '
    'stroke-linecap="round" stroke-linejoin="round"/></svg>'
)

ICONS = {
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M3 20c0-3.5 2.7-6 6-6s6 2.5 6 6M16 5a3.5 3.5 0 010 6.5M17 14.5c2.4.6 4 2.6 4 5.5"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
    "doctor": '<path d="M6 3v6a5 5 0 0010 0V3M11 14v2a5 5 0 0010 0v-2"/><circle cx="21" cy="11" r="2"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.8 2.8L16.5 9.5"/>',
    "grid": '<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>',
    "file": '<path d="M6 3h8l5 5v13H6zM14 3v5h5M9 13h7M9 17h5"/>',
}

STATUTS = {
    "Pending": ("#7A5C20", "#F6EBD0"),
    "Confirmed": ("#174E45", "#DCEAE0"),
    "Completed": ("#3F4945", "#E7E9E4"),
    "Cancelled": ("#8C3B30", "#F5E0DC"),
}

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:opsz,wght@9..40,400;9..40,500;9..40,700&family=Playfair+Display:ital,wght@0,500;0,600;1,500&display=swap');

:root{--forest:#123C35;--deep:#0E302A;--emerald:#174E45;--sage:#A8C3B0;--ivory:#F7F6F0;--cream:#EFEDE3;
      --gold:#C6A66B;--ink:#252D2A;--white:#FFF;--line:#E7E9E4;--muted:#5E6A65;}

html, body, .stApp, .stApp p, .stApp label, .stApp input, .stApp textarea, .stApp button,
.stApp li, .stApp [data-baseweb]{font-family:'DM Sans',system-ui,sans-serif;}
.stApp{background:var(--ivory) radial-gradient(900px 420px at 100% -5%,rgba(168,195,176,.28),transparent 70%);}
[data-testid="stHeader"]{background:transparent;}
.block-container{max-width:1180px;padding-top:2.8rem;padding-bottom:4rem;}
.stApp h1,.stApp h2,.stApp h3{font-family:'Playfair Display',Georgia,serif;color:var(--forest);font-weight:600;letter-spacing:-.01em;}

/* Sidebar */
[data-testid="stSidebar"]{background:linear-gradient(185deg,var(--forest) 0%,var(--deep) 100%);border-right:1px solid rgba(198,166,107,.28);}
[data-testid="stSidebar"] p,[data-testid="stSidebar"] label{color:#E9EFE9;}
[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] *,
[data-testid="stSidebar"] [data-testid="stSidebarHeader"] *{color:#E9EFE9;}
.st-key-menu [role="radiogroup"]{gap:4px;width:100%;}
.st-key-menu,.st-key-menu [data-testid="stRadio"],.st-key-menu div[data-testid="stElementContainer"]{width:100%;}
.st-key-menu [role="radiogroup"] label{width:100%;margin:0;padding:.62rem .8rem;border-radius:12px;border:1px solid transparent;transition:background .18s,transform .18s;cursor:pointer;}
.st-key-menu [role="radiogroup"] > div{width:100%;}
.st-key-menu [role="radiogroup"] label:hover{background:rgba(168,195,176,.13);transform:translateX(2px);}
.st-key-menu [role="radiogroup"] label:has(input:checked){background:rgba(247,246,240,.11);border-color:rgba(198,166,107,.45);box-shadow:inset 3px 0 0 var(--gold);}
.st-key-menu label[data-baseweb="radio"] > div:first-child,
.st-key-menu label[data-testid="stRadioOption"] > div > div:not([data-testid="stMarkdownContainer"]){display:none;}
.st-key-logout{border-top:1px solid rgba(168,195,176,.22);padding-top:1rem;margin-top:1.2rem;}
.st-key-logout button{width:100%;background:transparent;border:1px solid rgba(198,166,107,.55);color:#F2E7CF;}
.st-key-logout button:hover{background:var(--gold);border-color:var(--gold);color:var(--forest);}
.st-key-logout button:hover p{color:var(--forest);}

/* Buttons */
.stButton button,.stDownloadButton button{border-radius:12px;padding:.55rem 1.25rem;border:1px solid #CDD6CD;transition:transform .16s,box-shadow .16s,background .16s;}
.stButton button:hover,.stDownloadButton button:hover{transform:translateY(-1px);box-shadow:0 8px 18px rgba(18,60,53,.12);}
.stApp button[kind="primary"],.stApp [data-testid="stBaseButton-primary"]{background:var(--forest);border-color:var(--forest);color:#fff;}
.stApp button[kind="primary"] p,.stApp [data-testid="stBaseButton-primary"] p{color:#fff;}
.stApp button[kind="primary"]:hover,.stApp [data-testid="stBaseButton-primary"]:hover{background:var(--emerald);border-color:var(--gold);}

[class*="st-key-quick_"],[class*="st-key-quick_"] .stButton,[class*="st-key-quick_"] button{width:100%;}
[class*="st-key-quick_"] button{justify-content:flex-start;background:#fff;}
[class*="st-key-quick_"] button:hover{border-color:var(--gold);}
.mc-note-box{background:#fff;border:1px solid var(--line);border-left:3px solid var(--gold);border-radius:12px;padding:.85rem 1rem;}

/* Calendar */
.mc-clock{display:inline-block;margin-left:.9rem;padding:.12rem .65rem;border:1px solid rgba(198,166,107,.6);border-radius:99px;color:#fff;font-weight:700;letter-spacing:.08em;}
.st-key-calgrid [data-testid="stHorizontalBlock"]{flex-wrap:nowrap;gap:.1rem;}
.st-key-calgrid [data-testid="stColumn"]{min-width:0;flex:1 1 0;width:auto;display:flex;align-items:center;}
.st-key-calgrid [data-testid="stColumn"] *{min-width:0;}
.st-key-calgrid [data-testid="stElementContainer"],.st-key-calgrid .stButton{display:flex;justify-content:center;width:100%;}
.st-key-calgrid .stButton button{width:34px;height:34px;min-height:34px;padding:0;border-radius:50%;border:0;font-size:.82rem;}
.st-key-card_calendar{padding:1rem 1.1rem;}
.st-key-card_calendar [data-testid="stVerticalBlock"]{gap:.35rem;}
.mc-dow{text-align:center;font-size:.7rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#8A6D33;width:100%;}
.mc-noday{height:34px;}
.mc-legend{display:flex;flex-wrap:wrap;gap:.5rem 1.1rem;border-top:1px solid var(--line);padding-top:.8rem;font-size:.82rem;color:var(--muted);}
.mc-legend span{display:inline-flex;align-items:center;gap:.4rem;}
.mc-legend b{width:13px;height:13px;border-radius:50%;display:inline-block;}
.mc-slots{display:flex;flex-wrap:wrap;gap:.5rem;margin-top:.8rem;}
.mc-slots span{background:#DDE0DC;border-radius:99px;padding:.35rem .8rem;font-size:.85rem;font-weight:500;color:var(--ink);}

.st-key-calnav [data-testid="stHorizontalBlock"]{flex-wrap:nowrap;gap:.4rem;}
.st-key-calnav [data-testid="stColumn"]{min-width:0;width:auto;}
.st-key-calnav [data-testid="stColumn"]:first-child{flex:1 1 auto;}
.st-key-calnav [data-testid="stColumn"]:not(:first-child){flex:0 0 auto;}
.st-key-calnav h3{font-size:1.25rem;}

/* Management tables */
[class*="st-key-grid_"]{background:#fff;border:1px solid var(--line);border-radius:18px;overflow-x:auto;gap:0;box-shadow:0 10px 30px rgba(0,0,0,.05);}
[class*="st-key-gridhead_"],[class*="st-key-gridrow_"]{min-width:760px;padding:.7rem 1rem;}
[class*="st-key-gridhead_"]{background:var(--forest);padding-top:.95rem;padding-bottom:.95rem;}
[class*="st-key-gridhead_"] [data-testid="stMarkdownContainer"] p{margin:0;}
[class*="st-key-gridrow_"]{border-bottom:1px solid var(--line);transition:background .15s;}
[class*="st-key-gridrow_"]:hover{background:#FBFAF6;}
[class*="st-key-grid_"] [data-testid="stHorizontalBlock"]{flex-wrap:nowrap;gap:.6rem;}
[class*="st-key-grid_"] [data-testid="stColumn"]{min-width:0;}
[class*="st-key-gridrow_"] button{padding:.35rem .5rem;min-height:36px;background:#fff;}
[class*="st-key-gridrow_"] [class*="_Delete_"] button{color:#8C3B30;border-color:#E8C9C3;}
[class*="st-key-gridrow_"] [class*="_Delete_"] button:hover{background:#F5E0DC;}
.mc-th{font-size:.7rem;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:#EAD9B4;}
.mc-td{overflow-wrap:anywhere;font-size:.92rem;color:var(--ink);}
.mc-code{font-family:ui-monospace,Consolas,monospace;font-size:.84rem;background:var(--cream);border-radius:7px;padding:.12rem .45rem;}
.mc-person{display:flex;gap:10px;align-items:center;}
.mc-person .mc-av{flex-basis:36px;height:36px;font-size:.76rem;}

.st-key-login_wrap{border-radius:26px;box-shadow:0 24px 60px rgba(18,60,53,.16);overflow:hidden;background:#fff;}
.st-key-login_wrap [data-testid="stHorizontalBlock"]{gap:0;align-items:stretch;}
.st-key-login_wrap [data-testid="stColumn"]{min-width:0;}
.st-key-login_wrap .mc-login{min-height:640px;height:100%;border-radius:0;box-sizing:border-box;}
.st-key-login_wrap .st-key-card_login{min-height:640px;height:100%;box-sizing:border-box;border:0;border-radius:0;box-shadow:none;
  padding:2.4rem 2.8rem;display:flex;flex-direction:column;justify-content:center;}
@media (max-width:760px){
  .st-key-login_wrap [data-testid="stHorizontalBlock"]{flex-wrap:wrap;}
  .st-key-login_wrap .mc-login,.st-key-login_wrap .st-key-card_login{min-height:0;}
  .st-key-login_wrap .st-key-card_login{padding:1.6rem;}
}
.st-key-card_login .mc-page{margin-bottom:1rem;}

/* Inputs */
.stApp [data-testid="stTextInputRootElement"],.stApp [data-testid="stTextAreaRootElement"],
.stApp [data-testid="stDateInput"] [role="group"],.stApp [data-testid="stTimeInput"] [role="group"],
.stApp [data-testid="stSelectbox"] [role="group"],.stApp [data-testid="stMultiSelect"] [role="group"]{background:#fff;border-color:#D9DED7;}
.stApp [data-testid="stTextInputRootElement"] input,.stApp [data-testid="stTextInputRootElement"] > div{background:#fff;}
.stApp [data-baseweb="input"],.stApp [data-baseweb="textarea"],.stApp [data-baseweb="select"] > div,
.stApp [data-testid="stNumberInputContainer"]{background:#fff;border-radius:11px;border-color:#D9DED7;}
.stApp [data-baseweb="base-input"],.stApp [data-baseweb="input"] input,.stApp textarea{background:#fff;}
[class*="st-key-card_"]{background:#fff;border:1px solid var(--line);border-radius:18px;padding:1.35rem 1.45rem;box-shadow:0 10px 30px rgba(18,60,53,.055);}
[data-testid="stDataFrame"]{border:1px solid var(--line);border-radius:14px;overflow:hidden;background:#fff;}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] p{color:var(--forest);font-weight:700;}

/* Components */
.mc-hero{position:relative;overflow:hidden;border-radius:22px;padding:2rem 2.2rem;background:linear-gradient(120deg,var(--forest),var(--emerald));margin-bottom:1.2rem;}
.mc-hero .mc-date{color:var(--gold);font-size:.74rem;letter-spacing:.16em;text-transform:uppercase;margin-bottom:.55rem;}
.mc-hero .mc-title{font-family:'Playfair Display',Georgia,serif;color:#fff;font-size:2rem;line-height:1.2;max-width:70%;}
.mc-hero .mc-sub{color:var(--sage);margin-top:.45rem;max-width:68%;}
.mc-orbit{position:absolute;right:-30px;top:-55px;width:300px;height:300px;opacity:.9;}
.mc-orbit .spin{transform-origin:150px 150px;animation:mcspin 60s linear infinite;}
@keyframes mcspin{to{transform:rotate(360deg);}}
.mc-page{margin-bottom:1.35rem;}
.mc-eyebrow{color:#8A6D33;font-size:.72rem;letter-spacing:.18em;text-transform:uppercase;font-weight:700;}
.mc-page .mc-h{font-family:'Playfair Display',Georgia,serif;font-size:2.1rem;color:var(--forest);line-height:1.2;margin:.2rem 0;}
.mc-page .mc-p{color:var(--muted);}
.mc-page .mc-rule{width:54px;height:2px;background:var(--gold);margin-top:.8rem;}
.mc-stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:14px;margin-bottom:1.3rem;}
.mc-stat{background:#fff;border:1px solid var(--line);border-radius:18px;padding:1.1rem 1.2rem;box-shadow:0 8px 24px rgba(18,60,53,.05);transition:transform .18s,border-color .18s;}
.mc-stat:hover{transform:translateY(-3px);border-color:var(--gold);}
.mc-ico{width:38px;height:38px;border-radius:11px;background:var(--cream);display:flex;align-items:center;justify-content:center;color:var(--emerald);}
.mc-val{font-size:2rem;font-weight:700;color:var(--forest);line-height:1.1;margin-top:.75rem;}
.mc-lab{font-weight:500;color:var(--ink);}
.mc-hint{font-size:.8rem;color:var(--muted);margin-top:.15rem;}
.mc-section{display:flex;align-items:center;gap:12px;margin:1.3rem 0 .75rem;}
.mc-section span{font-family:'Playfair Display',Georgia,serif;font-size:1.3rem;color:var(--forest);white-space:nowrap;}
.mc-section i{flex:1;height:1px;background:linear-gradient(90deg,#D5CDB6,transparent);}
.mc-list{background:#fff;border:1px solid var(--line);border-radius:18px;overflow:hidden;}
.mc-row{display:flex;gap:14px;align-items:center;padding:.85rem 1.1rem;border-bottom:1px solid var(--line);}
.mc-row:last-child{border-bottom:0;}
.mc-av{flex:0 0 42px;height:42px;border-radius:13px;background:var(--forest);color:#EAD9B4;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:.86rem;}
.mc-grow{flex:1;min-width:0;overflow-wrap:anywhere;}
.mc-main{font-weight:700;color:var(--ink);}
.mc-meta{font-size:.84rem;color:var(--muted);}
.mc-badge{display:inline-block;border-radius:99px;padding:.18rem .68rem;font-size:.76rem;font-weight:700;white-space:nowrap;}
.mc-cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px;margin-bottom:1rem;}
.mc-card{background:#fff;border:1px solid var(--line);border-top:3px solid var(--sage);border-radius:16px;padding:1.05rem;transition:transform .18s,box-shadow .18s;}
.mc-card:hover{transform:translateY(-3px);box-shadow:0 14px 28px rgba(18,60,53,.09);}
.mc-card .mc-top{display:flex;gap:12px;align-items:center;margin-bottom:.7rem;}
.mc-profile{background:#fff;border:1px solid var(--line);border-radius:18px;padding:1.35rem;margin-bottom:.8rem;}
.mc-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin-top:1.1rem;padding-top:1.1rem;border-top:1px solid var(--line);}
.mc-k{font-size:.7rem;text-transform:uppercase;letter-spacing:.12em;color:#8A6D33;font-weight:700;}
.mc-v{color:var(--ink);overflow-wrap:anywhere;white-space:pre-wrap;}
.mc-time{position:relative;margin-left:8px;padding-left:22px;border-left:1px solid #CFC4A5;}
.mc-obs{position:relative;background:#fff;border:1px solid var(--line);border-radius:16px;padding:1rem 1.15rem;margin-bottom:12px;}
.mc-obs:before{content:"";position:absolute;left:-28px;top:20px;width:11px;height:11px;border-radius:50%;background:var(--gold);box-shadow:0 0 0 4px var(--ivory);}
.mc-empty{text-align:center;padding:2rem 1rem;border:1px dashed #C4D2C6;border-radius:18px;background:rgba(255,255,255,.6);margin-bottom:.8rem;}
.mc-empty .mc-ico{margin:0 auto .65rem;}
.mc-bar{margin-bottom:.8rem;}
.mc-bar div:first-child{display:flex;justify-content:space-between;font-size:.88rem;margin-bottom:.3rem;}
.mc-track{height:7px;background:var(--cream);border-radius:9px;overflow:hidden;}
.mc-fill{height:100%;background:var(--emerald);border-radius:9px;}
.mc-brand{display:flex;gap:12px;align-items:center;margin-bottom:1.3rem;}
.mc-brand b{display:block;font-family:'Playfair Display',Georgia,serif;font-size:1.35rem;color:#fff;font-weight:600;}
.mc-brand small{color:var(--gold);letter-spacing:.15em;text-transform:uppercase;font-size:.62rem;}
.mc-user{display:flex;gap:11px;align-items:center;background:rgba(168,195,176,.11);border-radius:14px;padding:.75rem;margin-bottom:.6rem;}
.mc-user .mc-av{background:var(--gold);color:var(--forest);}
.mc-user .mc-main{color:#fff;}
.mc-user .mc-meta{color:var(--sage);}
.mc-login{min-height:610px;border-radius:26px;padding:2.5rem;background:linear-gradient(155deg,var(--forest),var(--emerald));position:relative;overflow:hidden;display:flex;flex-direction:column;justify-content:space-between;}
.mc-login .mc-big{font-family:'Playfair Display',Georgia,serif;font-size:2.65rem;line-height:1.18;color:#fff;position:relative;}
.mc-login .mc-big em{color:#D9C08C;}
.mc-login .mc-note{color:var(--sage);margin-top:1rem;position:relative;}
.mc-login .mc-orbit{width:430px;height:430px;right:-170px;top:40px;opacity:.55;}
@media (max-width:760px){
  .mc-login{min-height:0;padding:1.6rem;gap:2rem;}
  .mc-login .mc-big{font-size:1.9rem;}
  .mc-hero{padding:1.4rem;} .mc-hero .mc-title,.mc-hero .mc-sub{max-width:100%;position:relative;}
  .mc-hero .mc-orbit{opacity:.25;} .mc-row{flex-wrap:wrap;}
}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important;}}
</style>
"""

ORBIT = (
    '<svg class="mc-orbit" viewBox="0 0 300 300" fill="none" aria-hidden="true">'
    '<circle cx="150" cy="150" r="62" stroke="#A8C3B0" stroke-opacity=".45"/>'
    '<circle cx="150" cy="150" r="98" stroke="#A8C3B0" stroke-opacity=".28"/>'
    '<g class="spin"><circle cx="150" cy="150" r="132" stroke="#C6A66B" stroke-opacity=".6" stroke-dasharray="2 9"/>'
    '<circle cx="150" cy="18" r="5" fill="#C6A66B"/><circle cx="52" cy="150" r="3.5" fill="#A8C3B0"/></g>'
    '<path d="M70 152h45l11-28 20 56 14-39 9 11h61" stroke="#C6A66B" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
    '</svg>'
)


def _html(code):
    # Single-line HTML so that Markdown never turns indented markup into a code block.
    st.markdown(code, unsafe_allow_html=True)


def e(value):
    text = "—" if value is None or value == "" else str(value)
    return escape(text).replace("\n", "<br>").replace("$", "&#36;")


def initiales(nom_complet):
    mots = [m for m in str(nom_complet).split() if m.lower().rstrip(".") != "dr"]
    return escape("".join(m[0] for m in mots[:2]).upper() or "•")


def icone(nom):
    return ('<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{ICONS[nom]}</svg>')


# One accent per role: (dark, medium, soft). The general admin keeps the green identity.
COULEURS = {
    "sousadmin": ("#3F2447", "#5B3566", "#CDB7D3"),   # plum
    "medecin": ("#16324A", "#22496A", "#AFC6D8"),     # midnight blue
    "patient": ("#6A2E22", "#8C4231", "#E4BFB1"),     # terracotta
}


def appliquer_theme(role=None):
    st.markdown(CSS, unsafe_allow_html=True)
    if role in COULEURS:
        fonce, moyen, doux = COULEURS[role]
        _html(f"<style>:root{{--forest:{fonce};--emerald:{moyen};--sage:{doux};--deep:{fonce};}}</style>")


def marque():
    return f'<div class="mc-brand">{LOGO.format(s=44)}<div><b>MediClinic</b><small>Care, connected</small></div></div>'


def barre_laterale(nom, role):
    _html(marque() + f'<div class="mc-user"><div class="mc-av">{initiales(nom)}</div>'
          f'<div class="mc-grow"><div class="mc-main">{e(nom)}</div><div class="mc-meta">{e(role)}</div></div></div>')


def panneau_connexion():
    _html(f'<div class="mc-login">{ORBIT}{marque()}<div><div class="mc-big">The Future of Healthcare,<br>'
          '<em>Designed Around People.</em></div><div class="mc-note">Appointments, availability and medical '
          'records, brought together in one calm space.</div></div></div>')


def accueil(date_texte, heure, titre_texte, message):
    _html(f'<div class="mc-hero">{ORBIT}<div class="mc-date">{e(date_texte)}<span class="mc-clock">{e(heure)}</span></div>'
          f'<div class="mc-title">{e(titre_texte)}</div><div class="mc-sub">{e(message)}</div></div>')


def entete(surtitre, titre_texte, description):
    _html(f'<div class="mc-page"><div class="mc-eyebrow">{e(surtitre)}</div><div class="mc-h">{e(titre_texte)}</div>'
          f'<div class="mc-p">{e(description)}</div><div class="mc-rule"></div></div>')


def section(texte):
    _html(f'<div class="mc-section"><span>{e(texte)}</span><i></i></div>')


def statistiques(cartes):
    """cartes: list of (icon, value, label, hint)."""
    _html('<div class="mc-stats">' + "".join(
        f'<div class="mc-stat"><div class="mc-ico">{icone(i)}</div><div class="mc-val">{e(v)}</div>'
        f'<div class="mc-lab">{e(l)}</div><div class="mc-hint">{e(h)}</div></div>'
        for i, v, l, h in cartes) + "</div>")


def badge(statut):
    texte, fond = STATUTS.get(statut, ("#3F4945", "#E7E9E4"))
    return f'<span class="mc-badge" style="color:{texte};background:{fond}">{e(statut)}</span>'


def vide(titre_texte, message, nom_icone="calendar"):
    _html(f'<div class="mc-empty"><div class="mc-ico">{icone(nom_icone)}</div>'
          f'<div class="mc-main">{e(titre_texte)}</div><div class="mc-meta">{e(message)}</div></div>')


def notification(texte):
    _html(f'<div class="mc-note-box">{e(texte)}</div>')


def badge_urgent():
    return '<span class="mc-badge" style="color:#8C3B30;background:#F5E0DC">Urgent</span>'


def pastille_etat(etat):
    texte, fond = STATUTS[{"Free": "Confirmed", "Open": "Confirmed", "Booked": "Pending", "Past": "Completed"}[etat]]
    return f'<span class="mc-badge" style="color:{texte};background:{fond}">{e(etat)}</span>'


def liste(lignes):
    """lignes: list of (name, detail, status or None[, urgent])."""
    _html('<div class="mc-list">' + "".join(
        f'<div class="mc-row"><div class="mc-av">{initiales(n)}</div><div class="mc-grow">'
        f'<div class="mc-main">{e(n)}</div><div class="mc-meta">{e(d)}</div></div>'
        f'<div style="display:flex;gap:.4rem;flex-wrap:wrap;justify-content:flex-end">'
        f'{badge_urgent() if urgent else ""}{badge(s) if s else ""}</div></div>'
        for n, d, s, *reste in lignes for urgent in [bool(reste and reste[0])]) + "</div>")


def profil(nom, sous_titre, champs):
    corps = "".join(f'<div><div class="mc-k">{e(k)}</div><div class="mc-v">{e(v)}</div></div>' for k, v in champs)
    _html(f'<div class="mc-profile"><div class="mc-row" style="padding:0;border:0"><div class="mc-av">{initiales(nom)}</div>'
          f'<div class="mc-grow"><div class="mc-main">{e(nom)}</div><div class="mc-meta">{e(sous_titre)}</div></div></div>'
          f'<div class="mc-fields">{corps}</div></div>')


def chronologie(observations):
    if not observations:
        vide("No observations yet", "Consultation notes will appear here.", "file")
        return
    _html('<div class="mc-time">' + "".join(
        f'<div class="mc-obs"><div class="mc-meta">{e(o.get("date"))} · Dr {e(o.get("medecin"))}</div>'
        f'<div class="mc-k" style="margin-top:.6rem">Observations</div><div class="mc-v">{e(o.get("observations"))}</div>'
        f'<div class="mc-k" style="margin-top:.6rem">Treatment</div><div class="mc-v">{e(o.get("traitement"))}</div></div>'
        for o in observations) + "</div>")


_SIGNATURE = re.compile(r"data:image/(png|jpeg);base64,[A-Za-z0-9+/=]+")


def _bloc(titre_texte, valeur):
    return (f'<div class="mc-k" style="margin-top:.6rem">{e(titre_texte)}</div>'
            f'<div class="mc-v">{e(valeur)}</div>')


def rapports(liste):
    """Signed consultation reports (newest first). Used by the doctor and by the patient."""
    if not liste:
        vide("No consultation report yet", "Signed reports appear here once an appointment is completed.", "file")
        return
    cartes = []
    for r in liste:
        mesures = [("Blood pressure", r.get("tension")),
                   ("Heart rate", f"{r['frequence_cardiaque']} bpm" if r.get("frequence_cardiaque") else None),
                   ("Temperature", f"{r['temperature']:g} °C" if r.get("temperature") else None),
                   ("Weight", f"{r['poids']:g} kg" if r.get("poids") else None)]
        mesures = [(k, v) for k, v in mesures if v]
        constantes = ('<div class="mc-fields" style="margin-top:.6rem;padding-top:.6rem">' + "".join(
            f'<div><div class="mc-k">{e(k)}</div><div class="mc-v">{e(v)}</div></div>' for k, v in mesures)
            + "</div>") if mesures else ""
        signature = r.get("signature") or ""
        image = (f'<img src="{signature}" alt="Doctor signature" style="max-height:64px;max-width:240px">'
                 if _SIGNATURE.fullmatch(signature) else "")
        cartes.append(
            f'<div class="mc-obs"><div class="mc-meta">{e(r.get("date"))} · Dr {e(r.get("medecin"))} · '
            f'Report #{e(r.get("id_rapport"))}</div>'
            + _bloc("Reason for visit", r.get("motif")) + _bloc("Symptoms and clinical findings", r.get("symptomes"))
            + constantes + _bloc("Diagnosis", r.get("diagnostic")) + _bloc("Treatment and prescription", r.get("traitement"))
            + _bloc("Recommendations and follow-up", r.get("recommandations"))
            + f'<div class="mc-k" style="margin-top:.6rem">Signature</div>{image}</div>')
    _html('<div class="mc-time">' + "".join(cartes) + "</div>")


def repartition(comptes):
    total = sum(comptes.values()) or 1
    _html("".join(
        f'<div class="mc-bar"><div><span>{e(k)}</span><b>{v}</b></div><div class="mc-track">'
        f'<div class="mc-fill" style="width:{100 * v / total:.0f}%;'
        f'{"background:#C6A66B" if k == "Pending" else "background:#C98B80" if k == "Cancelled" else ""}"></div></div></div>'
        for k, v in comptes.items()))


def tableau(donnees, colonnes=None):
    """Native st.dataframe (sorting, resizing and download are kept) with readable headers."""
    if not donnees:
        vide("Nothing here yet", "No data.", "file")
        return
    df = pd.DataFrame(donnees)
    if colonnes:
        df = df[[c for c in colonnes if c in df.columns]].rename(columns=colonnes)
    for c in df.columns:
        if df[c].isna().any():
            df[c] = df[c].map(lambda v: "—" if pd.isna(v) else str(int(v) if isinstance(v, float) else v))
    objet = df
    if "Status" in df.columns:
        def style(v):
            texte, fond = STATUTS.get(v, ("#252D2A", "#FFFFFF"))
            return f"color:{texte};background-color:{fond};font-weight:700"
        objet = df.style.map(style, subset=["Status"])
    if "Priority" in df.columns:
        def style_priorite(v):
            return "color:#8C3B30;background-color:#F5E0DC;font-weight:700" if v == "Urgent" else ""
        objet = (objet if objet is not df else df.style).map(style_priorite, subset=["Priority"])
    version = tuple(int(x) for x in st.__version__.split(".")[:2])
    largeur = {"width": "stretch"} if version >= (1, 50) else {"use_container_width": True}
    st.dataframe(objet, hide_index=True, **largeur)


# Calendar colour keys: status -> (circle colour, number colour, legend label)
JOURS = {
    "Free": ("#D5D9D4", "#252D2A", "Free time"),
    "Normal": ("#9CCBEA", "#10324A", "Appointment"),
    "Urgent": ("#D64545", "#FFFFFF", "Urgent appointment"),
}


def style_jour(cle, comptes, aujourdhui, choisi, passe):
    """CSS of one day: full circle for one state, split ring when the day mixes several."""
    presents = [s for s in JOURS if comptes and comptes[s]]
    fond, texte = "transparent", "#252D2A"
    if len(presents) == 1:
        fond, texte = JOURS[presents[0]][0], JOURS[presents[0]][1]
    elif presents:
        total, debut, parts = sum(comptes[s] for s in presents), 0.0, []
        for s in presents:
            fin = debut + 100 * comptes[s] / total
            parts.append(f"{JOURS[s][0]} {debut:.1f}% {fin:.1f}%")
            debut = fin
        fond = f"radial-gradient(closest-side,#fff 70%,transparent 72%),conic-gradient({','.join(parts)})"
    ombres = []
    if choisi:
        ombres.append("0 0 0 2px #fff,0 0 0 4px var(--forest)")
    opacite = ".55" if passe and not choisi else "1"
    sel = f".stApp .st-key-{cle} button"
    point = (f'{sel}::after{{content:"";position:absolute;left:50%;bottom:-8px;width:16px;height:3px;'
             'margin-left:-8px;border-radius:2px;background:#C6A66B;}') if aujourdhui else ""
    return (point + f"{sel}{{position:relative;background:{fond};box-shadow:{','.join(ombres) or 'none'};opacity:{opacite};}}"
            f"{sel} p{{color:{texte};font-weight:{700 if presents or aujourdhui else 400};}}")


def styles(regles):
    _html("<style>" + "".join(regles) + "</style>")


def legende():
    _html('<div class="mc-legend">' + "".join(
        f'<span><b style="background:{c}"></b>{label}</span>' for c, _, label in JOURS.values())
        + '<span><b style="border:3px solid var(--emerald);border-right-color:#D5D9D4"></b>Mixed day</span>'
        + '<span><b style="height:3px;border-radius:2px;background:#C6A66B"></b>Today</span></div>')


def creneaux(textes):
    _html('<div class="mc-slots">' + "".join(f"<span>{e(t)}</span>" for t in textes) + "</div>")


# Cells of the management tables (every value is escaped)
def titre_colonne(colonne, texte):
    colonne.markdown(f'<div class="mc-th">{escape(texte) or "&nbsp;"}</div>', unsafe_allow_html=True)


def cellule(colonne, contenu):
    """contenu: HTML built by the helpers below, or a plain '#id' string."""
    colonne.markdown(f'<div class="mc-td">{contenu}</div>', unsafe_allow_html=True)


def fort(v):
    return f"<b>{e(v)}</b>"


def discret(v):
    return f'<span class="mc-meta">{e(v)}</span>'


def code(v):
    return f'<span class="mc-code">{e(v)}</span>'


def double(principal, detail):
    return f'<b>{e(principal)}</b><div class="mc-meta">{e(detail)}</div>'


def personne(nom, detail):
    return (f'<div class="mc-person"><div class="mc-av">{initiales(nom)}</div><div>{double(nom, detail)}</div></div>')


def pastille(v):
    return f'<span class="mc-badge" style="background:var(--cream)">{e(v)}</span>'


def disponible(prochain):
    """prochain: readable next free time (e.g. "Mon 07 Dec · 19:00"), or None when fully booked."""
    texte, fond = STATUTS["Confirmed" if prochain else "Completed"]
    return f'<span class="mc-badge" style="color:{texte};background:{fond}">{e(prochain or "No free time")}</span>'


def note_mots_de_passe():
    st.caption("Passwords are stored encrypted and cannot be read back. A password you set during this "
               "session can be shown; for the others, use Edit to set a new one.")