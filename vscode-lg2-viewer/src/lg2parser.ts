// Parser pour les fichiers log GReddy e-Manage Ultimate (.lg2 version 3).
// Port fidèle de rebuild_client/src/emu_client/lg2.py (faits de format gates par capture).

export const LG2_HEADER_SIZE = 0x14bc;
export const LG2_RECORD_SIZE = 212;
export const LG2_CHANNEL_COUNT = 106;
export const LG2_DISPLAY_SLOT_COUNT = 72;
export const LG2_INVALID_VALUE = -4096;

export interface Lg2Header {
  cycleMs: number;
  sampleCount: number;
  year: number;
  month: number;
  day: number;
  hour: number;
  minute: number;
  second: number;
  version: number;
  fileSize: number;
  codeTable: number[]; // 72 octets, code canal = 1100 + code quand code > 0
  visibleOrder: number[]; // slots affichés, dans l'ordre
}

export interface Lg2ParseResult {
  header: Lg2Header;
  // Données brutes : sampleCount lignes x 106 colonnes (int16 signé little-endian).
  // Stockées en Int16Array à plat, index = sample * 106 + channelRecordIndex.
  raw: Int16Array;
  sampleCount: number;
}

export function sampleRateHz(h: Lg2Header): number {
  return h.cycleMs === 0 ? 0 : 1000 / h.cycleMs;
}

export function durationSeconds(h: Lg2Header): number {
  return (h.cycleMs * h.sampleCount) / 1000;
}

export function parseLg2(buffer: Uint8Array): Lg2ParseResult {
  if (buffer.length < LG2_HEADER_SIZE) {
    throw new Error(`Fichier trop petit pour un en-tête LG2 : ${buffer.length} octets`);
  }
  const view = new DataView(buffer.buffer, buffer.byteOffset, buffer.byteLength);

  const cycleMs = view.getUint16(0x00, true);
  const sampleCount = view.getUint32(0x04, true);
  const year = view.getUint16(0x08, true);
  const month = view.getUint16(0x0a, true);
  const day = view.getUint16(0x0c, true);
  const hour = view.getUint16(0x0e, true);
  const minute = view.getUint16(0x10, true);
  const second = view.getUint16(0x12, true);
  const version = buffer[0x14];

  const expectedSize = LG2_HEADER_SIZE + sampleCount * LG2_RECORD_SIZE;
  if (buffer.length !== expectedSize) {
    throw new Error(
      `Taille LG2 inattendue : attendu ${expectedSize}, obtenu ${buffer.length} ` +
        `(sampleCount=${sampleCount}). Le fichier est peut-être tronqué ou d'une autre version.`
    );
  }

  const codeTable: number[] = [];
  for (let i = 0; i < LG2_DISPLAY_SLOT_COUNT; i++) {
    codeTable.push(buffer[0x2c + i]);
  }
  const visibleOrder: number[] = [];
  for (let i = 0; i < LG2_DISPLAY_SLOT_COUNT; i++) {
    const slot = buffer[0x74 + i];
    if (slot === 0xff) {
      break;
    }
    visibleOrder.push(slot);
  }

  const header: Lg2Header = {
    cycleMs,
    sampleCount,
    year,
    month,
    day,
    hour,
    minute,
    second,
    version,
    fileSize: buffer.length,
    codeTable,
    visibleOrder,
  };

  // Charge la charge utile en int16 signé little-endian.
  const totalValues = sampleCount * LG2_CHANNEL_COUNT;
  const raw = new Int16Array(totalValues);
  let offset = LG2_HEADER_SIZE;
  for (let i = 0; i < totalValues; i++) {
    raw[i] = view.getInt16(offset, true);
    offset += 2;
  }

  return { header, raw, sampleCount };
}
