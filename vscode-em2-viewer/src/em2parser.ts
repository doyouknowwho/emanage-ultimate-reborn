// Parser pour les fichiers cartographie GReddy e-Manage Ultimate (.EM2).
//
// Format (confirmé par corrélation binaire + vérité terrain du logiciel d'origine,
// voir EMU REVERSE ENGINEERING - librairie/40_Formats_Offline/EM2_Cartes_Decodage_RETEX.md) :
//   Fichier = 0x337C octets = 0x2730 (snapshot) + 0x0800 + 0x044C (deux files persistantes).
//   Les cartes vivent dans le snapshot, à des bases de page fixes.
//   Disposition d'une page de carte :
//     base + 0x00 : axe colonnes, 16 x int16  (rpm)
//     base + 0x24 : axe lignes,   16 x int32  (tension ou pression, valeur /1000)
//     base + 0x64 : carte 16x16,  256 x int16 (valeur affichée = brut / 10)
//   Marqueur "non utilisé" : 0xFFFF (int16 -1) -> cellule vide.

import { decodeParams, DecodedParam } from './em2params';

export const EM2_FILE_SIZE = 0x337c;
export const MAP_COLS = 16;
export const MAP_ROWS = 16;
const COL_AXIS_OFFSET = 0x00;
const ROW_AXIS_OFFSET = 0x24;
const DATA_OFFSET = 0x64;
const UNUSED = -1; // int16 0xFFFF

export type RowUnit = 'V' | 'PSI' | '%';

export interface MapSpec {
  id: string;
  name: string;
  group: string;
  base: number; // base de page dans le snapshot
  rowUnit: RowUnit; // unité de l'axe lignes
  valueUnit: string; // unité des cellules
  valueScale: number; // affiché = brut * valueScale
  blankZeros?: boolean; // traiter 0 comme "non échantillonné" (data sampling)
  // 'generic' : axe colonnes int16 @+0x00, axe lignes int32 @+0x24 (÷1000), data @+0x64.
  // 'contig'  : pages CONTIG_0X20 (ex. page 0x08) : axe colonnes int16 @+0x00,
  //             axe lignes int16 @+0x20 (brut), data @+0x40.
  layout?: 'generic' | 'contig';
}

// Catalogue des cartes visibles dans le logiciel d'origine, offsets confirmés
// contre les captures d'écran de save1.EM2.
export const MAP_SPECS: MapSpec[] = [
  { id: 'airflow_adj', name: 'Airflow Adjustment Map', group: 'Airflow', base: 0x0244, rowUnit: 'V', valueUnit: '%', valueScale: 0.1 },
  { id: 'ij_adj_p', name: 'Injector Adjustment Map P (I/J Map1)', group: 'Injector', base: 0x07b0, rowUnit: 'V', valueUnit: 'Duty %', valueScale: 0.1 },
  { id: 'ij_adj_q', name: 'Injector Adjustment Map Q (I/J Map2)', group: 'Injector', base: 0x0a1c, rowUnit: 'PSI', valueUnit: 'Duty %', valueScale: 0.1 },
  { id: 'af_target', name: 'A/F Target Map', group: 'Injector', base: 0x1018, rowUnit: 'V', valueUnit: 'A/F', valueScale: 0.1 },
  { id: 'ign_adj_p', name: 'Ignition Adjustment Map P (Map1)', group: 'Ignition', base: 0x1880, rowUnit: 'V', valueUnit: 'deg', valueScale: 0.1 },
  { id: 'ign_adj_q', name: 'Ignition Adjustment Map Q (Map2)', group: 'Ignition', base: 0x1aec, rowUnit: 'PSI', valueUnit: 'deg', valueScale: 0.1 },
  { id: 'data_sampling', name: 'Data Sampling Map (A/F)', group: 'Sampling', base: 0x2358, rowUnit: 'V', valueUnit: 'A/F', valueScale: 0.1, blankZeros: true },
  // Carte de base interne (hors arbre UI), layout CONTIG_0X20. Vide dans tous les fichiers connus.
  { id: 'base_p08', name: 'Base Map (page 0x08, interne)', group: 'Base (interne)', base: 0x0c88, rowUnit: '%', valueUnit: '?', valueScale: 0.1, layout: 'contig', blankZeros: true },
];

export interface DecodedMap {
  id: string;
  name: string;
  group: string;
  rowUnit: RowUnit;
  valueUnit: string;
  colAxis: number[]; // rpm
  rowAxis: number[]; // tension/pression (déjà /1000)
  // cells[row][col] : valeur affichée, ou null si non utilisé/non échantillonné.
  cells: (number | null)[][];
  min: number | null;
  max: number | null;
  filledCount: number;
}

export interface Em2File {
  fileSize: number;
  maps: DecodedMap[];
  params: DecodedParam[];
}

const CONTIG_ROW_AXIS_OFFSET = 0x20;
const CONTIG_DATA_OFFSET = 0x40;

function decodeMap(view: DataView, spec: MapSpec): DecodedMap {
  const contig = spec.layout === 'contig';
  const dataOffset = contig ? CONTIG_DATA_OFFSET : DATA_OFFSET;

  const colAxis: number[] = [];
  for (let c = 0; c < MAP_COLS; c++) {
    colAxis.push(view.getInt16(spec.base + COL_AXIS_OFFSET + c * 2, true));
  }
  const rowAxis: number[] = [];
  for (let r = 0; r < MAP_ROWS; r++) {
    if (contig) {
      // axe lignes int16 brut (ex. charge/TP 1..100)
      rowAxis.push(view.getInt16(spec.base + CONTIG_ROW_AXIS_OFFSET + r * 2, true));
    } else {
      rowAxis.push(view.getInt32(spec.base + ROW_AXIS_OFFSET + r * 4, true) / 1000);
    }
  }
  const cells: (number | null)[][] = [];
  let min = Number.POSITIVE_INFINITY;
  let max = Number.NEGATIVE_INFINITY;
  let filledCount = 0;
  for (let r = 0; r < MAP_ROWS; r++) {
    const row: (number | null)[] = [];
    for (let c = 0; c < MAP_COLS; c++) {
      const raw = view.getInt16(spec.base + dataOffset + (r * MAP_COLS + c) * 2, true);
      if (raw === UNUSED || (spec.blankZeros && raw === 0)) {
        row.push(null);
        continue;
      }
      const v = raw * spec.valueScale;
      row.push(v);
      if (v < min) min = v;
      if (v > max) max = v;
      filledCount++;
    }
    cells.push(row);
  }
  return {
    id: spec.id,
    name: spec.name,
    group: spec.group,
    rowUnit: spec.rowUnit,
    valueUnit: spec.valueUnit,
    colAxis,
    rowAxis,
    cells,
    min: filledCount ? min : null,
    max: filledCount ? max : null,
    filledCount,
  };
}

export function parseEm2(buffer: Uint8Array): Em2File {
  if (buffer.length !== EM2_FILE_SIZE) {
    throw new Error(
      `Taille .EM2 inattendue : attendu ${EM2_FILE_SIZE} (0x337C) octets, obtenu ${buffer.length}. ` +
        `Le fichier est peut-être d'une autre version ou corrompu.`
    );
  }
  const view = new DataView(buffer.buffer, buffer.byteOffset, buffer.byteLength);
  const maps = MAP_SPECS.map((spec) => decodeMap(view, spec));
  const params = decodeParams(view);
  return { fileSize: buffer.length, maps, params };
}
