# Fiche technique — Injecteurs 550 cc (Mazda 626 FE3 / E85)

> Recherche approfondie vérifiée (juin 2026). Véhicule : Mazda 626 2.0 FE3 atmo, E85, e-Manage Ultimate.
> Statut des données : **proxy Denso RX-7** (donneur de référence), à confirmer au banc pour les valeurs absolues.

## 1. Identité

| Champ | Valeur |
|---|---|
| Désignation vendeur | « 550cc 52lb EVO / RX7 / 4G63T » |
| Fournisseur | KSM Motorsports |
| Quantité | 4 |
| **Identité réelle** | Clones du **Denso 550 cc, PN 195500-2020** |
| Application d'origine du modèle copié | **Mazda RX-7 13B-T turbo (1989-91)** |
| Hypothèse réfutée | « DEKA FI114700 » → **FAUX** |

> Pour toute courbe ou donnée fiable (débit, dead-time, latence), utiliser les specs du **Denso 550 RX-7** comme référence.

## 2. Débit

| Paramètre | Valeur |
|---|---|
| Débit nominal | **550 cc/min ≈ 52 lb/hr** |
| Pression de référence | **3 bar / 43,5 psi** |
| Dispersion clones | **±5 à 10 %** (exemplaires mesurés 544–600 cc) |

⚠️ Le débit réel d'un clone n'est **pas garanti** → **passage au banc** recommandé si la précision absolue compte (équilibrage des 4 + débit réel).

## 3. Électrique

| Paramètre | Valeur |
|---|---|
| Impédance | **Haute-Z, ~12–12,5 Ω** |
| Type | **Saturé** |
| Boîte de résistances | **Non requise** (pas de resistor pack / peltier) |

## 4. Dead-time (temps mort d'ouverture) — proxy Denso 550

| Tension batterie | Dead-time |
|---:|---:|
| 10 V | 1,24 ms |
| 11 V | 1,04 ms |
| 12 V | 0,87 ms |
| 13 V | 0,75 ms |
| **13,5 V** | **~0,70 ms** ← valeur retenue |
| 14 V | 0,64 ms |
| 15 V | 0,55 ms |

> Valeur constante **0,70 ms** utilisée dans le calcul (aucun canal de tension batterie loggé → pas de compensation tension dynamique).

## 5. E85 — point critique

⚠️ **Joints Viton / FKM obligatoires.**
Le nitrile / NBR **gonfle et se dégrade** à l'éthanol. Les clones bon marché montent parfois du NBR → **à vérifier physiquement sur tes injecteurs**.

## 6. Non-linéarité (impact tuning, surtout au ralenti)

| Plage de pulse-width | Comportement |
|---|---|
| **> ~2 ms** | Modèle linéaire fiable |
| **1–2 ms** | Zone utilisable mais **non proportionnelle** |
| **< ~1 ms** | « Falaise » — comportement erratique |

> Au ralenti (~1,8 ms), une erreur de **0,1 ms de dead-time ≈ 11 % d'erreur carburant**.
> → Le mélange / la conso au ralenti restent une **estimation**, pas une mesure fiable.

## 7. Compensation dans l'e-Manage

- Passage d'origine **364 cc → 550 cc** = **ratio de débit 1,51×**.
- Se traduit par un **+5 % constant** sur l'I/J Adjustment Map (réglé dans le logiciel d'origine, visible à tous les régimes).

## 8. Modèle de consommation (canal dérivé 1190 « Consommation », L/h)

```
L/h = 4 × (rpm / 2) × max(0, durée_sortie_ms − 0,70) × 550 × 1e-6
```

- Hypothèse : injection **séquentielle**, 1 injection / 720°.
- Repli sur duty-cycle si durée ou rpm manquants.
- Exemple : ralenti **754 rpm / 1,8 ms → 0,91 L/h**.
- **L/100 km** : nécessite la vitesse véhicule (canal « Vehicle Speed Input » existant, slot live encore à caler en roulant).

## 9. À faire / à confirmer

- [ ] Vérifier la matière des joints (Viton vs NBR) — **bloquant E85**.
- [ ] Banc : débit réel des 4 + équilibrage.
- [ ] Courbe dead-time réelle des clones (vs proxy Denso).
- [ ] Caler le slot live « Vehicle Speed » pour activer le L/100 km.
