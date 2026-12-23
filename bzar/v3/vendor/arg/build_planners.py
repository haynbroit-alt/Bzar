#!/usr/bin/env python3
"""NOVARYS - 5 planners imprimables (FR + EN). Genere par code (reportlab). Usage: python3 build_planners.py"""
import math, os
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

D = "/usr/share/fonts/truetype/dejavu/"
for n, f in (("S","DejaVuSans"),("SB","DejaVuSans-Bold"),("FB","DejaVuSerif-Bold")):
    pdfmetrics.registerFont(TTFont(n, D + f + ".ttf"))
W, H = A4
M = 15 * mm
ACC = {  # couleur par planner
 "budget": ("#1f5f8b", "#e8f1f8"), "debt": ("#8b2f3c", "#f8eaec"), "wedding": ("#9a6b8f", "#f6edf4"),
 "school": ("#2e7d5b", "#e9f5ee"), "habit": ("#c07a1a", "#fbf1e1")}
MONTHS = {"fr": ["Janvier","Février","Mars","Avril","Mai","Juin","Juillet","Août","Septembre","Octobre","Novembre","Décembre"],
          "en": ["January","February","March","April","May","June","July","August","September","October","November","December"]}

class P:  # contexte d'une page
    def __init__(s, c, lang, key, title):
        s.c, s.lang, s.key, s.title = c, lang, key, title
        s.col = colors.HexColor(ACC[key][0]); s.tint = colors.HexColor(ACC[key][1])
    def L(s, fr, en): return fr if s.lang == "fr" else en

def header(p, sub=""):
    c = p.c
    c.setFillColor(p.col); c.rect(0, H - 26*mm, W, 26*mm, fill=1, stroke=0)
    c.setFillColor(colors.white); c.setFont("FB", 17); c.drawString(M, H - 16*mm, p.title)
    if sub:
        c.setFont("S", 9.5); c.drawRightString(W - M, H - 16*mm, sub)
    c.setFont("S", 7.5); c.setFillColor(colors.HexColor("#777777"))
    c.drawString(M, 8*mm, "NOVARYS"); c.drawRightString(W - M, 8*mm, str(c.getPageNumber()))

def label(p, x, y, txt, size=9, bold=True):
    p.c.setFillColor(p.col); p.c.setFont("SB" if bold else "S", size); p.c.drawString(x, y, txt)

def table(p, x, ytop, widths, nrows, rowh, heads, shade_first=False):
    c = p.c; tw = sum(widths)
    c.setFillColor(p.tint); c.rect(x, ytop - rowh, tw, rowh, fill=1, stroke=0)
    c.setFillColor(p.col); c.setFont("SB", 8.2)
    cx = x
    for w, h in zip(widths, heads):
        c.drawString(cx + 2*mm, ytop - rowh + 2.6*mm, h); cx += w
    c.setStrokeColor(colors.HexColor("#b9b9b9")); c.setLineWidth(0.5)
    for r in range(nrows + 1):
        yy = ytop - rowh * (r + 1); c.line(x, yy, x + tw, yy)
    c.line(x, ytop, x + tw, ytop)
    cx = x
    for w in widths + [0]:
        c.line(cx, ytop, cx, ytop - rowh * (nrows + 1)); cx += w
    return ytop - rowh * (nrows + 1)

def checks(p, x, ytop, n, rowh, width, items=None, size=9):
    c = p.c; c.setStrokeColor(colors.HexColor("#8a8a8a")); c.setLineWidth(0.6)
    for i in range(n):
        yy = ytop - rowh * (i + 1)
        c.rect(x, yy + 1.8*mm, 3.6*mm, 3.6*mm, fill=0, stroke=1)
        c.setStrokeColor(colors.HexColor("#c9c9c9")); c.line(x + 6*mm, yy + 1*mm, x + width, yy + 1*mm)
        c.setStrokeColor(colors.HexColor("#8a8a8a"))
        if items and i < len(items):
            c.setFillColor(colors.HexColor("#222222")); c.setFont("S", size); c.drawString(x + 6.5*mm, yy + 2*mm, items[i])
    return ytop - rowh * n

def rosette(c, cx, cy, r, col, n=8):
    c.saveState(); c.translate(cx, cy); c.setStrokeColor(col); c.setLineWidth(1.1)
    for k, f in enumerate((1, .78, .56)):
        pts = []
        for i in range(2 * n):
            a = math.pi * i / n + k * math.pi / (2 * n)
            rr = r * f * (1 if i % 2 == 0 else .5)
            pts.append((rr * math.cos(a), rr * math.sin(a)))
        pth = c.beginPath(); pth.moveTo(*pts[0])
        for q in pts[1:]: pth.lineTo(*q)
        pth.close(); c.drawPath(pth, fill=0, stroke=1)
    c.circle(0, 0, r * 1.05, stroke=1, fill=0); c.restoreState()

def cover(p, subtitle, what):
    c = p.c
    c.setFillColor(p.tint); c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setStrokeColor(p.col); c.setLineWidth(2.5); c.rect(10*mm, 10*mm, W - 20*mm, H - 20*mm, fill=0, stroke=1)
    c.setLineWidth(0.8); c.rect(13*mm, 13*mm, W - 26*mm, H - 26*mm, fill=0, stroke=1)
    rosette(c, W / 2, H - 95*mm, 52*mm, p.col)
    c.setFillColor(p.col); c.setFont("FB", 34)
    words = p.title.split(" ")
    mid = (len(words) + 1) // 2
    c.drawCentredString(W / 2, H / 2 - 12*mm, " ".join(words[:mid]))
    c.drawCentredString(W / 2, H / 2 - 28*mm, " ".join(words[mid:]))
    c.setFont("S", 12); c.setFillColor(colors.HexColor("#444444"))
    c.drawCentredString(W / 2, H / 2 - 44*mm, subtitle)
    c.setFont("S", 10)
    for i, line in enumerate(what):
        c.drawCentredString(W / 2, H / 2 - 62*mm - i * 6*mm, line)
    c.setFont("SB", 11); c.setFillColor(p.col); c.drawCentredString(W / 2, 22*mm, "NOVARYS")

def howto(p, lines, tips_title):
    header(p, "")
    c = p.c; y = H - 42*mm
    label(p, M, y, tips_title, 13); y -= 10*mm
    c.setFillColor(colors.HexColor("#222222")); c.setFont("S", 10.5)
    for ln in lines:
        c.drawString(M, y, "•  " + ln); y -= 8*mm
    c.setFont("S", 8); c.setFillColor(colors.HexColor("#777777"))
    c.drawString(M, 20*mm, p.L("Document d'organisation à usage personnel. Mise en page générée par programme informatique (assistance IA). Ne remplace pas un conseil professionnel.",
                              "Personal organization document. Layout generated by computer program (AI-assisted). Not professional advice."))
    c.showPage()

# ---------------------------------------------------------------- planners
def budget(c, lang):
    p = P(c, lang, "budget", p0 := ("Planner Budget Mensuel" if lang == "fr" else "Monthly Budget Planner"))
    cover(p, p.L("12 mois · Bilan annuel · Objectifs d'épargne", "12 months · Yearly summary · Savings goals"),
          [p.L("Revenus, dépenses fixes et variables, épargne", "Income, fixed and variable expenses, savings"),
           p.L("A4 imprimable · PDF · Usage personnel", "Printable A4 · PDF · Personal use")]); c.showPage()
    howto(p, [p.L("Remplissez d'abord les revenus, puis les dépenses fixes.", "Fill in income first, then fixed expenses."),
              p.L("Notez le prévu avant le mois, le réel pendant le mois.", "Write planned before the month, actual during it."),
              p.L("Le solde = revenus - dépenses. Visez un solde positif.", "Balance = income - expenses. Aim for a positive balance."),
              p.L("Fixez un objectif d'épargne, même petit, chaque mois.", "Set a savings goal each month, even a small one."),
              p.L("Le bilan annuel (dernière page) montre où va votre argent.", "The yearly summary (last page) shows where your money goes.")],
          p.L("Comment l'utiliser", "How to use it"))
    for m in range(12):
        header(p, MONTHS[lang][m]); y = H - 34*mm
        label(p, M, y, p.L("REVENUS", "INCOME"), 10)
        y = table(p, M, y - 2*mm, [70*mm, 55*mm, 40*mm], 3, 7*mm, [p.L("Source", "Source"), p.L("Prévu", "Planned"), p.L("Réel", "Actual")]) - 7*mm
        label(p, M, y, p.L("DÉPENSES FIXES (loyer, factures, abonnements...)", "FIXED EXPENSES (rent, bills, subscriptions...)"), 10)
        y = table(p, M, y - 2*mm, [70*mm, 55*mm, 40*mm], 7, 7*mm, [p.L("Dépense", "Expense"), p.L("Prévu", "Planned"), p.L("Réel", "Actual")]) - 7*mm
        label(p, M, y, p.L("DÉPENSES VARIABLES (courses, transport, loisirs...)", "VARIABLE EXPENSES (groceries, transport, fun...)"), 10)
        y = table(p, M, y - 2*mm, [70*mm, 55*mm, 40*mm], 6, 7*mm, [p.L("Dépense", "Expense"), p.L("Prévu", "Planned"), p.L("Réel", "Actual")]) - 8*mm
        for i, t in enumerate((p.L("Total revenus", "Total income"), p.L("Total dépenses", "Total expenses"), p.L("Solde", "Balance"), p.L("Épargne du mois", "Saved this month"))):
            label(p, M + (i % 2) * 90*mm, y - (i // 2) * 11*mm, t + " : ____________", 9.5)
        c.showPage()
    header(p, p.L("Bilan annuel", "Yearly summary")); y = H - 34*mm
    rows = 12
    table(p, M, y, [38*mm, 47*mm, 47*mm, 48*mm], rows, 11*mm, [p.L("Mois", "Month"), p.L("Revenus", "Income"), p.L("Dépenses", "Expenses"), p.L("Épargne", "Savings")])
    for i in range(12):
        c.setFillColor(colors.HexColor("#222222")); c.setFont("S", 9); c.drawString(M + 2*mm, y - 11*mm * (i + 1) - 7*mm, MONTHS[lang][i])
    c.showPage()

def debt(c, lang):
    p = P(c, lang, "debt", "Suivi de Dettes" if lang == "fr" else "Debt Payoff Tracker")
    cover(p, p.L("Liste · Plan de remboursement · Suivi visuel", "List · Payoff plan · Visual tracker"),
          [p.L("Voyez vos dettes diminuer, case après case", "Watch your debts shrink, box by box"),
           p.L("A4 imprimable · PDF · Usage personnel", "Printable A4 · PDF · Personal use")]); c.showPage()
    howto(p, [p.L("Listez toutes vos dettes (page 3) avec solde, taux et mensualité.", "List every debt (page 3) with balance, rate and payment."),
              p.L("Choisissez : méthode boule de neige (la plus petite d'abord) ou avalanche (le taux le plus élevé d'abord).", "Pick: snowball (smallest first) or avalanche (highest rate first)."),
              p.L("Cochez une case à chaque paiement sur les pages de suivi.", "Tick a box for each payment on the tracker pages."),
              p.L("Fêtez chaque dette soldée !", "Celebrate every debt paid off!")],
          p.L("Comment l'utiliser", "How to use it"))
    header(p, p.L("Mes dettes", "My debts")); y = H - 34*mm
    table(p, M, y, [42*mm, 30*mm, 22*mm, 30*mm, 24*mm, 32*mm], 10, 12*mm,
          [p.L("Dette", "Debt"), p.L("Solde départ", "Start balance"), p.L("Taux %", "Rate %"), p.L("Mensualité", "Payment"), p.L("Priorité", "Priority"), p.L("Date cible", "Target date")])
    c.showPage()
    for k in range(3):
        header(p, p.L("Suivi dette", "Debt tracker") + f" {k + 1}"); y = H - 34*mm
        label(p, M, y, p.L("Dette : ", "Debt: ") + "______________________________   " + p.L("Montant : ", "Amount: ") + "__________", 10)
        label(p, M, y - 10*mm, p.L("Chaque case = un paiement ou une tranche. Coloriez au fur et à mesure.", "Each box = a payment or slice. Color as you go."), 8.5, False)
        gy = y - 22*mm; bw = 22*mm
        for r in range(10):
            for q in range(7):
                x = M + q * (bw + 3*mm); yy = gy - r * (bw * 0.62 + 3*mm)
                c.setStrokeColor(p.col); c.setFillColor(p.tint); c.roundRect(x, yy - bw * 0.62, bw, bw * 0.62, 2*mm, fill=1, stroke=1)
                c.setFillColor(colors.HexColor("#888888")); c.setFont("S", 7); c.drawString(x + 1.5*mm, yy - 4*mm, str(r * 7 + q + 1))
        c.showPage()
    header(p, p.L("Journal des paiements", "Payment log")); y = H - 34*mm
    table(p, M, y, [28*mm, 55*mm, 30*mm, 30*mm, 37*mm], 20, 11*mm,
          [p.L("Date", "Date"), p.L("Dette", "Debt"), p.L("Montant", "Amount"), p.L("Reste dû", "Remaining"), p.L("Note", "Note")])
    c.showPage()

def wedding(c, lang):
    p = P(c, lang, "wedding", "Planning de Mariage" if lang == "fr" else "Wedding Planner")
    cover(p, p.L("Calendrier · Budget · Invités · Prestataires", "Timeline · Budget · Guests · Vendors"),
          [p.L("Tout organiser sans rien oublier", "Organize everything, forget nothing"),
           p.L("A4 imprimable · PDF · Usage personnel", "Printable A4 · PDF · Personal use")]); c.showPage()
    tl = [("12 mois", "12 months", ["Fixer le budget global", "Définir la date et le lieu", "Dresser une première liste d'invités", "Choisir témoins et cortège"],
           ["Set the overall budget", "Pick date and venue", "Draft the guest list", "Choose wedding party"]),
          ("9-6 mois", "9-6 months", ["Réserver traiteur et photographe", "Choisir tenues", "Envoyer les save-the-date", "Organiser le transport"],
           ["Book caterer and photographer", "Choose outfits", "Send save-the-dates", "Plan transport"]),
          ("5-3 mois", "5-3 months", ["Envoyer les faire-part", "Choisir alliances et décoration", "Prévoir musique et animation", "Essayer le menu"],
           ["Send invitations", "Choose rings and decor", "Plan music and entertainment", "Taste the menu"]),
          ("2-1 mois", "2-1 months", ["Confirmer tous les prestataires", "Finaliser le plan de table", "Dernières essayages", "Préparer les discours"],
           ["Confirm all vendors", "Finalize seating plan", "Final fittings", "Prepare speeches"]),
          ("Dernière semaine", "Final week", ["Confirmer horaires avec chacun", "Préparer valise et documents", "Remettre les enveloppes aux prestataires", "Se reposer !"],
           ["Confirm timings with everyone", "Pack bags and documents", "Prepare vendor envelopes", "Rest!"])]
    for a, b, fi, en in tl:
        pass
    header(p, p.L("Calendrier", "Timeline")); y = H - 34*mm
    for a, b, fi, en in tl:
        label(p, M, y, p.L(a, b).upper(), 10.5); y -= 3*mm
        y = checks(p, M, y, 4, 7*mm, W - 2*M, fi if lang == "fr" else en) - 5*mm
    c.showPage()
    header(p, "Budget"); y = H - 34*mm
    cats = ["Lieu", "Traiteur", "Tenues", "Photo / vidéo", "Musique", "Décoration", "Fleurs", "Alliances", "Transport", "Faire-part", "Divers"] if lang == "fr" else \
           ["Venue", "Catering", "Outfits", "Photo / video", "Music", "Decor", "Flowers", "Rings", "Transport", "Invitations", "Misc"]
    table(p, M, y, [60*mm, 38*mm, 38*mm, 38*mm], 14, 10*mm, [p.L("Poste", "Item"), p.L("Prévu", "Planned"), p.L("Réel", "Actual"), p.L("Payé", "Paid")])
    for i, t in enumerate(cats):
        c.setFillColor(colors.HexColor("#222222")); c.setFont("S", 9); c.drawString(M + 2*mm, y - 10*mm * (i + 1) - 7*mm, t)
    c.showPage()
    for k in range(3):
        header(p, p.L("Liste d'invités", "Guest list") + f" {k + 1}/3"); y = H - 34*mm
        table(p, M, y, [8*mm, 62*mm, 24*mm, 24*mm, 24*mm, 38*mm], 22, 9.5*mm,
              ["#", p.L("Nom", "Name"), p.L("Invité", "Invited"), "RSVP", p.L("Table", "Table"), p.L("Note", "Note")])
        c.showPage()
    header(p, p.L("Prestataires", "Vendors")); y = H - 34*mm
    table(p, M, y, [38*mm, 42*mm, 36*mm, 30*mm, 34*mm], 14, 14*mm,
          [p.L("Rôle", "Role"), p.L("Nom", "Name"), p.L("Contact", "Contact"), p.L("Acompte", "Deposit"), p.L("Solde / date", "Balance / date")])
    c.showPage()
    header(p, p.L("Notes et idées", "Notes and ideas")); y = H - 38*mm
    c.setStrokeColor(colors.HexColor("#c9c9c9"))
    for i in range(24): c.line(M, y - i * 9.5*mm, W - M, y - i * 9.5*mm)
    c.showPage()

def school(c, lang):
    p = P(c, lang, "school", "Planner Rentrée Scolaire" if lang == "fr" else "Back-to-School Planner")
    cover(p, p.L("Emploi du temps · Devoirs · Fournitures · Agenda", "Timetable · Homework · Supplies · Agenda"),
          [p.L("Pour élèves, étudiants et parents", "For students, pupils and parents"),
           p.L("A4 imprimable · PDF · Usage personnel", "Printable A4 · PDF · Personal use")]); c.showPage()
    header(p, p.L("Emploi du temps", "Timetable")); y = H - 34*mm
    days = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi"] if lang == "fr" else ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    table(p, M, y, [24*mm] + [31.2*mm] * 5, 10, 20*mm, [p.L("Heure", "Time")] + days)
    c.showPage()
    header(p, p.L("Fournitures à acheter", "Supplies to buy")); y = H - 36*mm
    items = ["Cahiers", "Stylos", "Crayons", "Règle / équerre", "Calculatrice", "Cartable", "Trousse", "Colle / ciseaux"] if lang == "fr" else \
            ["Notebooks", "Pens", "Pencils", "Ruler / set square", "Calculator", "Backpack", "Pencil case", "Glue / scissors"]
    checks(p, M, y, 26, 8.7*mm, W - 2*M, items)
    c.showPage()
    for k in range(4):
        header(p, p.L("Suivi des devoirs", "Homework tracker") + f" {k + 1}/4"); y = H - 34*mm
        table(p, M, y, [24*mm, 42*mm, 62*mm, 28*mm, 24*mm], 18, 11*mm,
              [p.L("Date", "Date"), p.L("Matière", "Subject"), p.L("À faire", "To do"), p.L("Pour le", "Due"), p.L("Fait", "Done")])
        c.showPage()
    header(p, p.L("Dates à retenir (contrôles, examens, sorties)", "Key dates (tests, exams, trips)")); y = H - 34*mm
    table(p, M, y, [32*mm, 80*mm, 68*mm], 16, 12*mm, [p.L("Date", "Date"), p.L("Événement", "Event"), p.L("Matière / lieu", "Subject / place")])
    c.showPage()
    header(p, p.L("Objectifs et notes", "Goals and notes")); y = H - 40*mm
    label(p, M, y, p.L("Mes 3 objectifs de l'année", "My 3 goals for the year"), 11); y -= 6*mm
    y = checks(p, M, y, 3, 11*mm, W - 2*M) - 8*mm
    c.setStrokeColor(colors.HexColor("#c9c9c9"))
    for i in range(18): c.line(M, y - i * 9*mm, W - M, y - i * 9*mm)
    c.showPage()

def habit(c, lang):
    p = P(c, lang, "habit", "Suivi d'Habitudes" if lang == "fr" else "Habit Tracker")
    cover(p, p.L("12 mois · 31 jours · 10 habitudes par mois", "12 months · 31 days · 10 habits per month"),
          [p.L("Cochez chaque jour, voyez la régularité", "Tick every day, see your consistency"),
           p.L("A4 paysage imprimable · PDF · Usage personnel", "Printable A4 landscape · PDF · Personal use")]); c.showPage()
    c.setPageSize((H, W))
    for m in range(12):
        # page paysage
        c.setFillColor(p.col); c.rect(0, W - 22*mm, H, 22*mm, fill=1, stroke=0)
        c.setFillColor(colors.white); c.setFont("FB", 16); c.drawString(M, W - 14*mm, MONTHS[lang][m])
        c.setFont("S", 9); c.drawRightString(H - M, W - 14*mm, p.title)
        x0, y0, hw, dw, rh = M, W - 28*mm, 48*mm, 6.2*mm, 11.5*mm
        c.setFillColor(p.tint); c.rect(x0, y0 - rh, hw + dw * 31, rh, fill=1, stroke=0)
        c.setFillColor(p.col); c.setFont("SB", 8); c.drawString(x0 + 2*mm, y0 - rh + 3.5*mm, p.L("Habitude", "Habit"))
        c.setFont("S", 6.5)
        for d in range(31): c.drawCentredString(x0 + hw + dw * d + dw / 2, y0 - rh + 3.5*mm, str(d + 1))
        c.setStrokeColor(colors.HexColor("#b9b9b9")); c.setLineWidth(0.4)
        for r in range(11):
            yy = y0 - rh * (r + 1); c.line(x0, yy, x0 + hw + dw * 31, yy)
        c.line(x0, y0, x0 + hw + dw * 31, y0)
        for d in range(32): c.line(x0 + hw + dw * d, y0, x0 + hw + dw * d, y0 - rh * 11)
        c.line(x0, y0, x0, y0 - rh * 11)
        c.setFillColor(colors.HexColor("#777777")); c.setFont("S", 7.5)
        c.drawString(M, 12*mm, p.L("Cochez ou coloriez la case chaque jour. Objectif du mois : ", "Tick or color the box each day. Goal for the month: ") + "______________________________")
        c.drawRightString(H - M, 8*mm, "NOVARYS · " + str(c.getPageNumber()))
        c.showPage()
    c.setPageSize(A4)
    header(p, p.L("Bilan de l'année", "Year in review")); y = H - 34*mm
    table(p, M, y, [38*mm, 47*mm, 47*mm, 48*mm], 12, 11*mm, [p.L("Mois", "Month"), p.L("Habitude réussie", "Best habit"), p.L("À améliorer", "To improve"), p.L("Note /10", "Score /10")])
    for i in range(12):
        c.setFillColor(colors.HexColor("#222222")); c.setFont("S", 9); c.drawString(M + 2*mm, y - 11*mm * (i + 1) - 7*mm, MONTHS[lang][i])
    c.showPage()

BUILD = {"budget": budget, "debt": debt, "wedding": wedding, "school": school, "habit": habit}
NAMES = {"budget": "planner-budget", "debt": "suivi-dettes", "wedding": "planning-mariage", "school": "planner-rentree", "habit": "suivi-habitudes"}
if __name__ == "__main__":
    out = os.path.dirname(os.path.abspath(__file__))
    for key, fn in BUILD.items():
        for lang in ("fr", "en"):
            f = os.path.join(out, f"{NAMES[key]}-{lang}.pdf")
            c = canvas.Canvas(f, pagesize=A4); c.setTitle(NAMES[key]); c.setAuthor("NOVARYS")
            fn(c, lang); c.save(); print(f)
