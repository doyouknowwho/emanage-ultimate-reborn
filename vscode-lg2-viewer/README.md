# EMU `.lg2` Log Viewer

Extension VS Code qui ouvre les fichiers log **GReddy e-Manage Ultimate** (`.lg2`,
version 3) directement dans l'éditeur, sans logiciel d'origine ni Python.

Ouvrez n'importe quel `.lg2` : un tableau de bord s'affiche avec

- **En-tête** : nombre de samples, cadence (ms / Hz), durée, date/heure d'enregistrement, version.
- **Graphique temporel** multi-canaux (canvas), chaque courbe normalisée sur son propre min/max,
  avec curseur de survol affichant la valeur réelle de chaque canal à l'instant pointé.
- **Liste des 106 canaux** avec recherche, libellé, ID, unité et plage de valeurs ;
  cochez/décochez pour ajouter ou retirer une courbe. Les canaux constants sont grisés.
- **Export CSV** des canaux actuellement affichés (axe temps + valeurs d'affichage).

## Format décodé

Port TypeScript fidèle de `rebuild_client/src/emu_client/lg2.py` :
en-tête `0x14BC`, enregistrements de 212 octets = 106 `int16` little-endian,
marqueur invalide `-4096`, séquence de canaux `1101..1210` (sans `1178..1181`).
Le catalogue des libellés/unités/échelles (`media/catalog.json`) est extrait des
ressources d'origine (`e-manage2US.txt`, `em2_scale.def`).

## Développement

```powershell
npm install
npm run compile      # ou: npm run watch
```

Appuyez sur `F5` dans VS Code pour lancer un *Extension Development Host*,
puis ouvrez un fichier `.lg2`.

Packaging d'un `.vsix` installable :

```powershell
npx @vscode/vsce package
code --install-extension emu-lg2-viewer-0.1.0.vsix
```
