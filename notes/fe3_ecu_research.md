# Recherche — ECU Mazda FE3 (626 GD 1989) : richesse soudaine + ralenti bas

Synthèse d'une recherche multi-sources adversariale (2026-06). 5 angles, 18 sources, 25 affirmations vérifiées (16 confirmées, 9 réfutées). Cible : Mazda 626 GD coupé GT (GD7652), moteur FE3 FE-DOHC 2.0 16V EGI, ECU d'origine, catalysé d'origine mais cata+O2 retirés (boucle ouverte), E85 + e-Manage + injecteurs 550cc. Symptôme : λ ~0,70 collé (ralenti ET ~1950 tr/min), ralenti effondré ~700 (vs 800), apparu après un cycle coupure→contact moteur chaud, persistant.

## Verdict
Le capteur de température d'eau EST une vraie entrée de fueling du FE3 (Code 09) avec enrichissement de chauffe piloté par température → un faux-froid PEUT commander une richesse persistante (cohérent avec λ 0,70). MAIS un signal "froid" doit faire MONTER le ralenti (ISC cold idle-up) ; le ralenti BAS observé contredit un faux-froid pur — sauf si le mélange trop riche noie le moteur sous la cible ISC (plausible, non tranché). L'O2 retirée n'est PAS la cause (simple boucle ouverte sur map de base, pas de mode riche). Cause racine non tranchée par les sources → lecture des codes + tests physiques indispensables.

## Réponses (confiance)
1. **Enrichissement température : OUI** (haute). Water thermosensor = entrée surveillée (Code 09) ; failsafe = valeur fixe substituée (~40 °C EGI / 50 °C ISC) ; la température conditionne le passage en boucle fermée. % d'enrichissement froid spécifique FE3 NON documenté.
2. **Faux-froid → enrichissement persistant** (haute, mécanisme). NTC : R haute = froid → ECU enrichit. (La version "→ fumée noire" réfutée 1-2.)
3. **DISCRIMINANT (haute, 3-0)** : ISC dédié (BAC + soupape d'air thermo) ; froid → ralenti PLUS HAUT. Ralenti bas (700) = incohérent avec faux-froid pur. Réconciliation possible : sur-richesse qui noie le ralenti sous la cible (question ouverte).
4. **O2/boucle fermée (haute)** : FE3 catalysé = closed-loop (codes 15 O2 + 17 Feedback). Sans O2 = boucle ouverte sur map de base. PAS de mode failsafe riche. Débrancher O2 ne met pas de code.
5. **Symptôme CTS documenté** : démarrage chaud difficile = faux-CHAUD → PAUVRE (opposé du symptôme). Riche/fumée noire non établi pour ce moteur (réfuté 1-2).
6. **Auto-diag (haute)** : ponter TEN+GND, LED entre B+ et FEN ; longs 1,2 s = dizaines, courts 0,4 s = unités. Code 09 = water thermo ; 08 = airflow ; 10 = temp air ; 15 = O2. ⚠️ B+ = +12V vif 30A.
7. **Capteur (haute)** : NTC ~2000-3000 Ω froid / 200-400 Ω chaud. Code 09 (eau, ECU) ≠ Code 10 (air). Distinct de la sonde de jauge tableau de bord. Courbe/emplacement exact FE3 à recouper.
8. **Autres causes (moyenne)** : TSB "cold-start rich / FPR abîmé par alcool" = moteur FS 2000-2002, PAS FE3 (réfuté). Restent : débitmètre fil chaud qui surestime l'air → plus de fuel ; surpression/fuite carburant ; interaction piggyback. Non départagées par les sources.
9. **Verdict** : doute non infondé (enrichissement température réel) mais ralenti bas + clamp failsafe + O2 non coupable → pas de conclusion certaine sans codes/tests.

## Réfuté (NE PAS s'appuyer dessus)
- O2 absente → tourne riche pour "protéger" (1-2) ; débrancher O2 → code/MIL (0-3).
- FPR abîmé par E85 → riche / E85 agent causal (0-3) — TSB pour FS, pas FE3.
- CTS → fumée noire/riche directement sourcé (1-2).
- "Idle mixture réglable" sur cette plateforme (0-3).

## Sources principales
- Manuel atelier 626/MX-6 (manualslib, p150+) — primaire : ISC, codes, failsafe.
- philmcfadden.co.uk (Mazda diagnostic box) — secondaire : procédure codes, B+/FEN/TEN.
- enginebasics / tpautorepair / mycarspecs — blogs : principes EFI génériques (closed/open loop, NTC).
- import-car.com TSB — primaire mais HORS sujet (moteur FS).

## Caveats
Sources surtout US (F2/FS), pas FE3 européen ; codes transposables (haute confiance) mais valeurs FE3 (enrichissement %, courbe R-T, fast-idle) non prouvées. Aucune source n'explique directement le combo λ 0,70 + ralenti bas + apparition au contact. Le piggyback e-Manage / injecteurs 550 restent une variable de confusion non analysée (hors périmètre).
