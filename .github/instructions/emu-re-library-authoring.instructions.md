---
name: "EMU RE Library Authoring"
description: "Use when writing or updating the EMU reverse engineering library in the EMU REVERSE ENGINEERING - librairie folder. Enforces full rewriting from evidence without reusing source prose from docs."
applyTo: "EMU REVERSE ENGINEERING - librairie/**/*.md"
---
# Regles de redaction de la librairie EMU

- Utiliser `docs/` comme corpus de comprehension, d'audit et de verification, jamais comme source de prose reutilisable.
- Rediger depuis les faits, les claims normalises et les preuves, pas depuis la structure d'un document source.
- Le verbatim est autorise uniquement pour les identifiants irreductibles: noms de fonctions, adresses, octets, constantes, noms de fichiers, noms de DLL et courtes chaines techniques si elles sont necessaires.
- Ne pas reprendre les titres ou l'ordre de sections des documents existants. La taxonomie cible de la librairie pilote la structure finale.
- Chaque document technique final doit, sauf exception justifiee, contenir: `Objectif`, `Perimetre`, `Faits etablis`, `Mecanismes/Structures`, `Inconnues`, `Implications pratiques`, `Sources amont`.
- Rendre visible le niveau de preuve avec l'un des statuts suivants selon le contexte: `Confirme`, `Correlation partielle`, `Hypothese de travail`, `Archive`.
- Garder un seul sujet principal et une seule couche technique dominante par document.
- Privilegier un francais technique concis, explicite et maintenable.
- Les documents de gouvernance et d'index peuvent adapter leur structure, mais doivent rester factuels et operationnels.
