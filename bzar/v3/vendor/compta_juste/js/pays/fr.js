// @ts-check
/**
 * Compta Juste — règles FRANCE (micro-entrepreneur et particulier), en vigueur en 2026.
 * Chaque chiffre renvoie à une source officielle ouverte et vérifiée (voir /methode et sources/verification.json).
 * Pour ajouter un pays : créer pays/xx.js avec la même forme (SOURCES, ACTIVITES, SEUILS, ECHEANCES, MENTIONS) et l'ajouter à pays/index.js.
 * Taux en « points de base » (1 % = 100) pour calculer en entiers exacts ; montants en centimes.
 */
export const PAYS = "FR";
export const MAJ = "2026-12-05";

/** @type {Record<string, {titre:string, url:string, editeur:string}>} */
export const SOURCES = {
  seuils_micro: { titre: "Quels sont les nouveaux seuils de la micro-entreprise ? (2026-2028)", url: "https://entreprendre.service-public.gouv.fr/actualites/A18813", editeur: "Service Public Entreprendre" },
  seuils_urssaf: { titre: "2026 : nouveaux seuils de chiffre d'affaires ou de recettes", url: "https://www.autoentrepreneur.urssaf.fr/portail/accueil/sinformer-sur-le-statut/toutes-les-actualites/2026--modification-des-seuils-de.html", editeur: "Urssaf auto-entrepreneur" },
  tva_franchise: { titre: "Franchise en base de TVA", url: "https://entreprendre.service-public.gouv.fr/vosdroits/F21746", editeur: "Service Public Entreprendre" },
  loi_2025_1044: { titre: "Loi n° 2025-1044 du 3 novembre 2025 (article 293 B du CGI)", url: "https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000052485808", editeur: "Légifrance" },
  taux_micro_social: { titre: "Régime micro-social : taux de cotisations 2026", url: "https://entreprendre.service-public.gouv.fr/vosdroits/F37353", editeur: "Service Public Entreprendre" },
  taux_bnc_urssaf: { titre: "Évolution des taux de cotisations des auto-entrepreneurs", url: "https://www.urssaf.fr/accueil/actualites/taux-cotisations-autoentrepeneur.html", editeur: "Urssaf" },
  mentions_facture: { titre: "Mentions obligatoires sur une facture", url: "https://entreprendre.service-public.gouv.fr/vosdroits/F31808", editeur: "Service Public Entreprendre" },
  facture_electronique: { titre: "Tout savoir sur la facturation (facture électronique)", url: "https://entreprendre.service-public.gouv.fr/vosdroits/F23208", editeur: "Service Public Entreprendre" },
  delais_paiement: { titre: "Délais de paiement entre professionnels et pénalités de retard", url: "https://entreprendre.service-public.gouv.fr/vosdroits/F23211", editeur: "Service Public Entreprendre" },
  obligations_comptables: { titre: "Obligations comptables du micro-entrepreneur", url: "https://entreprendre.service-public.gouv.fr/vosdroits/F23266", editeur: "Service Public Entreprendre" },
  registres: { titre: "Registres obligatoires du micro-entrepreneur", url: "https://entreprendre.service-public.gouv.fr/vosdroits/F36018", editeur: "Service Public Entreprendre" },
  cfe_2026: { titre: "CFE 2026 : date limite de paiement le 15 décembre 2026", url: "https://www.impots.gouv.fr/actualite/cfe-etou-ifer-2026-date-limite-de-paiement-des-avis-dimpot-le-15-decembre-2026-inclus", editeur: "impots.gouv.fr" },
  cfe_micro: { titre: "Un micro-entrepreneur doit-il payer la CFE ?", url: "https://entreprendre.service-public.gouv.fr/vosdroits/F23999", editeur: "Service Public Entreprendre" },
  declarer_payer: { titre: "Déclarer et payer mes cotisations", url: "https://www.autoentrepreneur.urssaf.fr/portail/accueil/une-question/toutes-les-fiches-pratiques/declarer-et-payer-mes-cotisation.html", editeur: "Urssaf auto-entrepreneur" },
  regime_fiscal: { titre: "Régime fiscal de la micro-entreprise", url: "https://entreprendre.service-public.gouv.fr/vosdroits/F23267", editeur: "Service Public Entreprendre" },
  cfp: { titre: "Contribution à la formation professionnelle des micro-entrepreneurs", url: "https://entreprendre.service-public.gouv.fr/vosdroits/F23459", editeur: "Service Public Entreprendre" },
  faux_rib: { titre: "Que faire en cas de fraude au virement ou au « faux RIB » ?", url: "https://www.cybermalveillance.gouv.fr/tous-nos-contenus/fiches-reflexes/que-faire-en-cas-de-fraude-au-virement-ou-au-faux-rib", editeur: "Cybermalveillance.gouv.fr" },
  arnaques_entrepreneurs: { titre: "Entrepreneurs : sachez comment éviter les arnaques", url: "https://www.economie.gouv.fr/dgccrf/les-fiches-pratiques/entrepreneurs-sachez-comment-eviter-les-arnaques", editeur: "DGCCRF" },
  devis_depasse: { titre: "Contester la facture d'un artisan qui dépasse le devis", url: "https://www.service-public.gouv.fr/particuliers/vosdroits/R24080", editeur: "Service Public" },
  devis_obligatoire: { titre: "Devis obligatoire : activités concernées", url: "https://www.service-public.gouv.fr/particuliers/vosdroits/F31144", editeur: "Service Public" },
};

/** Activités du micro-entrepreneur. taux = cotisations sociales 2026 ; vl = versement libératoire ; abatt = abattement fiscal ; cfp = formation pro. */
export const ACTIVITES = {
  vente: { nom: "Je vends des objets ou de la nourriture", court: "Vente", taux: 1230, vl: 100, abatt: 7100, cfp: 10, groupe: "vente", src: "taux_micro_social" },
  service_bic: { nom: "Je fais des services (artisan, commerçant)", court: "Services (BIC)", taux: 2120, vl: 170, abatt: 5000, cfp: 30, groupe: "service", src: "taux_micro_social" },
  bnc: { nom: "Profession libérale", court: "Libéral (BNC)", taux: 2560, vl: 220, abatt: 3400, cfp: 20, groupe: "service", src: "taux_bnc_urssaf" },
  cipav: { nom: "Profession libérale à la Cipav", court: "Libéral Cipav", taux: 2320, vl: 220, abatt: 3400, cfp: 20, groupe: "service", src: "taux_micro_social" },
};
/** Note : la CFP de l'artisan est 0,3 % ; celle du commerçant 0,1 % (source cfp). Pour « service_bic », on retient 0,3 % (artisan) par prudence, affiché « estimation ». */

/** Seuils annuels en centimes, hors taxes. */
export const SEUILS = {
  micro: { vente: 20310000, service: 8360000, src: "seuils_micro" },
  tva: { vente: { base: 8500000, majore: 9350000 }, service: { base: 3750000, majore: 4125000 }, src: "tva_franchise" },
  compte_dedie: { montant: 1000000, src: "obligations_comptables" }, // CA > 10 000 € deux années civiles consécutives
};

/** Retards de paiement entre professionnels (2e semestre 2026). */
export const RETARD = { taux_penalites: 1240, plancher: 825, indemnite: 4000, delai_defaut_jours: 30, delai_max_jours: 60, src: "delais_paiement" };
export const PENALITE_DECLARATION_OUBLIEE = 6010; // 60,10 € par déclaration manquante (source obligations_comptables)

/** Mentions obligatoires d'une facture émise par un micro-entrepreneur (source mentions_facture). */
export const MENTIONS = [
  { cle: "numero", nom: "un numéro unique de facture" },
  { cle: "date", nom: "la date de la facture" },
  { cle: "siren", texte: true, nom: "votre numéro SIREN" },
  { cle: "ei", texte: true, nom: "la mention « EI » ou « Entrepreneur individuel »" },
  { cle: "client", nom: "le nom du client" },
  { cle: "designation", nom: "ce qui a été vendu ou fait (désignation)" },
  { cle: "total", nom: "le prix total" },
  { cle: "tva293b", texte: true, nom: "la mention « TVA non applicable, art. 293 B du CGI »", si: "franchise" },
  { cle: "echeance", nom: "la date à laquelle le paiement doit être fait" },
  { cle: "penalites", texte: true, nom: "le taux des pénalités de retard", si: "pro" },
  { cle: "indemnite40", texte: true, nom: "l'indemnité forfaitaire de 40 € pour frais de recouvrement", si: "pro" },
];

/** Mots qui signalent une « offre » déguisée en obligation (annuaires, faux registres) : source arnaques_entrepreneurs. */
export const MOTS_ARNAQUE = ["annuaire", "inscription obligatoire", "référencement obligatoire", "répertoire professionnel", "mise en conformité rgpd", "mise à jour annuelle obligatoire"];

const fin = (a, m) => new Date(Date.UTC(a, m, 0)).toISOString().slice(0, 10); // dernier jour du mois m (1-12)
/** Échéances de déclaration Urssaf (source declarer_payer) : mois M déclaré au plus tard le dernier jour de M+1 ; trimestres au 30/04, 31/07, 31/10, 31/01. */
export function echeanceUrssaf(periodicite, annee, mois) {
  if (periodicite === "trimestre") { const t = Math.floor((mois - 1) / 3); const m = t * 3 + 4; return m > 12 ? fin(annee + 1, 1) : fin(annee, m); }
  return mois === 12 ? fin(annee + 1, 1) : fin(annee, mois + 1);
}
/** Échéances fixes de l'année (sources cfe_2026, cfe_micro, cfp). */
export const ECHEANCES_FIXES = [
  { mmjj: "12-15", titre: "Payer la CFE (cotisation foncière des entreprises)", detail: "Sauf l'année de création de l'entreprise : elle est exonérée.", src: "cfe_2026" },
  { mmjj: "12-31", titre: "Si vous avez créé votre entreprise cette année : déposer la déclaration initiale de CFE (1447-C-SD)", detail: "Elle sert à calculer la CFE de l'an prochain.", src: "cfe_micro" },
];
