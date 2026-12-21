// Décodage des paramètres scalaires d'un fichier .EM2 (page 0x01 = 0x0080..0x023C).
//
// Offsets confirmés contre la vérité terrain (captures d'écran de save1.EM2) et les
// diffs A/B (notamment Main Logger cycle à 0x0218). Voir le RETEX :
// EMU REVERSE ENGINEERING - librairie/40_Formats_Offline/EM2_Cartes_Decodage_RETEX.md
//
// Les champs "enum/dropdown" (Airflow Meter Spec, sensor analogique, etc.) sont des
// index vers des tables internes de l'exe et ne sont PAS décodés ici (les nommer sans
// la table serait faux). Seuls les champs au sens fermé sont exposés.

export type ParamKind = 'i16' | 'u8' | 'string' | 'enum';

export interface ParamSpec {
  tab: string;
  label: string;
  offset: number;
  kind: ParamKind;
  scale?: number; // affiché = brut * scale (i16/u8)
  unit?: string;
  decimals?: number;
  maxlen?: number; // string
  enumKey?: 'afc_sw' | 'airflow_type'; // enum
}

// Airflow Meter Type (combobox, ordre des libellés ressources e-manage2US.txt).
const AIRFLOW_METER_TYPE: Record<number, string> = {
  0: 'Hotwire',
  1: 'Pressure',
  2: 'Flap',
  3: 'Karman',
};

// Airflow Meter Spec — table id->nom décodée depuis afc_sw.dat (record = id u8 + name[19]).
// L'id est stocké DIRECTEMENT dans l'EM2 (@0x97), pas un index de tableau (ids non séquentiels).
const AFC_SW: Record<number, string> = {
  1: 'NS_HW-2', 2: 'NS_HW-3', 4: 'NS_HW-5', 5: 'NS_HW-6', 6: 'NS_HW-7', 7: 'NS_HW-8',
  9: 'NS_HW-10', 10: 'NS_HW-11', 11: 'NS_HW-12', 32: 'TY_HW-1', 33: 'TY_HW-2', 34: 'TY_HW-3',
  35: 'TY_HW-4', 36: 'TY_HW-5', 37: 'TY_HW-6', 64: 'TY_PR-1', 65: 'TY_PR-2', 66: 'TY_PR-3',
  67: 'NS_PR-3', 71: 'TY_FL-1', 72: 'TY_FL-2', 74: 'TY_FL-4', 96: 'SB_HW-1', 97: 'SB_HW-2',
  98: 'SB_HW-3', 99: 'SB_HW-4', 131: 'MT_KR-1', 132: 'MT_KR-2', 135: 'MT_HW-1', 138: 'HN_PR-1',
  139: 'HN_PR-2', 140: 'HN_PR-3', 141: 'HN_PR-4', 160: 'MZ_HW-1', 162: 'MZ_HW-3', 163: 'MZ_HW-4',
  166: 'MZ_PR-1', 170: 'MZ_FL-2', 172: 'MZ_FL-4', 173: 'MZ_FL-5', 192: 'SD_PR-1', 193: 'SD_PR-2',
  194: 'SD_PR-3',
};

const ENUM_TABLES: Record<string, Record<number, string>> = {
  afc_sw: AFC_SW,
  airflow_type: AIRFLOW_METER_TYPE,
};

export interface DecodedParam {
  tab: string;
  label: string;
  offset: number;
  value: string; // déjà formaté
  unit: string;
}

export const PARAM_SPECS: ParamSpec[] = [
  // Vehicle
  { tab: 'Vehicle', label: 'Engine Code', offset: 0x9d, kind: 'string', maxlen: 16 },
  { tab: 'Vehicle', label: 'Engine Size', offset: 0x82, kind: 'i16', unit: 'cc' },
  { tab: 'Vehicle', label: '# of Cylinders', offset: 0x92, kind: 'u8' },
  { tab: 'Vehicle', label: 'Airflow Meter Type', offset: 0x90, kind: 'enum', enumKey: 'airflow_type' },
  { tab: 'Vehicle', label: 'Airflow Meter Spec', offset: 0x97, kind: 'enum', enumKey: 'afc_sw' },
  { tab: 'Vehicle', label: 'Crank Angle Type', offset: 0x88, kind: 'string', maxlen: 8 },
  { tab: 'Vehicle', label: 'Vehicle Speed Pulse', offset: 0x94, kind: 'u8' },
  { tab: 'Vehicle', label: 'Vehicle Speed Adj.', offset: 0x95, kind: 'u8', unit: '%' },
  // Throttle
  { tab: 'Throttle', label: 'Throttle MIN', offset: 0xd8, kind: 'i16', scale: 0.01, unit: 'V', decimals: 2 },
  { tab: 'Throttle', label: 'Throttle MAX', offset: 0xdc, kind: 'i16', scale: 0.01, unit: 'V', decimals: 2 },
  // CH Setting
  { tab: 'CH Setting', label: 'Anti Engine Stall ON', offset: 0x100, kind: 'i16', scale: 0.1, unit: 'C', decimals: 1 },
  // Front Panel
  { tab: 'Front Panel', label: 'OPTION1 range low', offset: 0x10c, kind: 'i16', scale: 0.01, unit: 'A/F', decimals: 2 },
  { tab: 'Front Panel', label: 'OPTION1 range high', offset: 0x10e, kind: 'i16', scale: 0.01, unit: 'A/F', decimals: 2 },
  { tab: 'Front Panel', label: 'Warning RPM', offset: 0x168, kind: 'i16', unit: 'rpm' },
  // A/F Target
  { tab: 'A/F Target', label: 'Rpm Start', offset: 0x184, kind: 'i16', unit: 'rpm' },
  { tab: 'A/F Target', label: 'Water Temp high', offset: 0x17a, kind: 'i16', unit: 'C' },
  { tab: 'A/F Target', label: 'Start Time', offset: 0x17c, kind: 'i16', unit: 'Sec' },
  { tab: 'A/F Target', label: 'Feedback Cycle', offset: 0x17e, kind: 'i16', unit: 'ms' },
  { tab: 'A/F Target', label: 'Feedback Amount', offset: 0x180, kind: 'i16', scale: 0.1, unit: '%', decimals: 1 },
  // I/J
  { tab: 'I/J', label: 'I/J Size Before', offset: 0x1c4, kind: 'i16', unit: 'cc/min' },
  { tab: 'I/J', label: 'I/J Size After', offset: 0x1cc, kind: 'i16', unit: 'cc/min' },
  // IGN
  { tab: 'IGN', label: 'IGN Cut Start', offset: 0x1ea, kind: 'i16', unit: 'rpm' },
  { tab: 'IGN', label: 'IGN cut rpm', offset: 0x1ec, kind: 'i16', unit: 'rpm' },
  { tab: 'IGN', label: 'Shift Up', offset: 0x1ee, kind: 'i16', unit: 'rpm' },
  { tab: 'IGN', label: 'Throttle Position', offset: 0x1fa, kind: 'i16', unit: '%' },
  // Main Logger
  { tab: 'Main Logger', label: 'Cycle', offset: 0x218, kind: 'i16', unit: 'ms' },
  // Data Sampling (isolé par les fichiers A/B Upper_TP_Sampling_*)
  { tab: 'Data Sampling', label: 'Upper T.P. Sampling', offset: 0x25be, kind: 'u8' },
  // A/T Shift
  { tab: 'A/T Shift', label: 'rpm Condition', offset: 0x22c, kind: 'i16', unit: 'rpm' },
  { tab: 'A/T Shift', label: 'Shift-up Condition', offset: 0x22e, kind: 'i16', unit: 'rpm/50ms' },
  { tab: 'A/T Shift', label: 'Shift-up Time', offset: 0x230, kind: 'i16', unit: 'ms' },
  { tab: 'A/T Shift', label: 'Shift-down Condition', offset: 0x234, kind: 'i16', unit: 'rpm/50ms' },
  { tab: 'A/T Shift', label: 'Shift-down Time', offset: 0x236, kind: 'i16', unit: 'ms' },
  { tab: 'A/T Shift', label: 'T.P. Condition', offset: 0x23a, kind: 'i16', unit: '%' },
];

function decodeString(view: DataView, offset: number, maxlen: number): string {
  const bytes: number[] = [];
  for (let i = 0; i < maxlen; i++) {
    const c = view.getUint8(offset + i);
    if (c === 0) break;
    bytes.push(c);
  }
  return String.fromCharCode(...bytes);
}

export function decodeParams(view: DataView): DecodedParam[] {
  return PARAM_SPECS.map((spec) => {
    let value: string;
    if (spec.kind === 'string') {
      value = decodeString(view, spec.offset, spec.maxlen ?? 16) || '(vide)';
    } else if (spec.kind === 'enum') {
      const raw = view.getUint8(spec.offset);
      const table = spec.enumKey ? ENUM_TABLES[spec.enumKey] : undefined;
      value = (table && table[raw]) || `index ${raw}`;
    } else {
      const raw = spec.kind === 'u8' ? view.getUint8(spec.offset) : view.getInt16(spec.offset, true);
      const scaled = raw * (spec.scale ?? 1);
      value = spec.decimals != null ? scaled.toFixed(spec.decimals) : String(scaled);
    }
    return { tab: spec.tab, label: spec.label, offset: spec.offset, value, unit: spec.unit ?? '' };
  });
}
