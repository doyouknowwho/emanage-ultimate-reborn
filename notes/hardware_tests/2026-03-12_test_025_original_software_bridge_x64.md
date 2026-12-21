# Test 025 - Original software bridge x64

## Statut
- Execution live sur boitier branche, moteur allume.
- Resultat final: `ok`.

## Objectif
- Valider que `eManagerII.exe` d'origine fonctionne sur Windows 10 x64 au-dessus d'un remplacement `EmgUsb.dll` user-mode, sans dependance runtime au driver noyau Vista 32 bits.

## Safety mode
- `guarded-write`

## Script / logiciel de test
- Lancement: `bridge_emgusb/launch_original_with_bridge.ps1 -Build`
- Shim charge par l'EXE: `bridge_emgusb/shim/out/EmgUsb.dll`
- Broker local: `rebuild_client/run_emgusb_bridge.py`

## Observations
- `EMGUSB_IsConnected` retourne positif dans le shim des l'ouverture de l'application.
- `EMGUSB_Open(0)` ouvre le bridge et la premiere trame `connect` envoyee par l'EXE est `a01101004130323332a13200000000008d`.
- Une reponse handshake live valide est observee sur le boitier reel: `a11101003032333327ee00000000000090`.
- L'EXE entre ensuite dans un short poll stable avec `a0050600ab` puis `a10506802c`.
- Quand l'UI demande des pages runtime, le broker observe des lectures `A0 07 04` de l'EXE et des reponses device `A1 xx 04` valides. Exemples vus sur `page 1E`: `a00704001e08d1` puis `a12704001e08...`, `a00704001e0bd4` puis `a12704001e0b...`.
- Le flux runtime reste actif dans les lectures longues du shim; les buffers bruts contiennent des segments `A2 DD 08` interleaves pendant la session live pilotee par l'EXE.

## Incident ferme pendant la session
- Le clic sur certaines maps ne cassait pas l'USB. Il declenchait une auto-reparation InstallShield du produit `GReddy e-manage Ultimate`.
- Les evenements `MsiInstaller` ont montre que la key path attendue etait `C:\Users\<you>\Desktop\<original software folder>\2.32\logiciel\eManagerII.exe` et que cette ressource n'existait plus.
- Le lanceur publie maintenant une jonction de ce chemin legacy vers `bridge_emgusb/runtime/eManagerII-bridge`. Apres ce correctif, l'utilisateur a confirme que l'application fonctionnait completement et aucun nouvel evenement `MsiInstaller` n'a ete observe dans la session active.

## Conclusion
- Le bridge x64 ferme bien la chaine minimale demandee avec le logiciel original: detection du boitier, ouverture de session, echange USB stable, lecture runtime explicite et absence de dependance runtime au driver noyau 32 bits historique.