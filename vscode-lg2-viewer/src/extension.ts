import * as vscode from 'vscode';
import {
  parseLg2,
  sampleRateHz,
  durationSeconds,
  LG2_HEADER_SIZE,
  LG2_RECORD_SIZE,
  LG2_CHANNEL_COUNT,
  LG2_INVALID_VALUE,
} from './lg2parser';

// Métadonnées d'un canal, indexées PAR channel_id dans catalog.json.
// Le mapping record_index -> channel_id n'est PAS fixe : il est défini
// par fichier dans l'en-tête (code_table). Voir notes/handoff_lg2_channel_mapping_fix.md.
interface ChannelMeta {
  label: string;
  label_unit: string | null;
  display_unit: string;
  scale_factor: number;
  offset: number;
  scale_status: string;
}
type Catalog = Record<string, ChannelMeta>;

export function activate(context: vscode.ExtensionContext) {
  context.subscriptions.push(Lg2EditorProvider.register(context));
}

export function deactivate() {}

class Lg2Document implements vscode.CustomDocument {
  constructor(
    public readonly uri: vscode.Uri,
    public readonly data: Uint8Array
  ) {}
  dispose(): void {}
}

class Lg2EditorProvider implements vscode.CustomReadonlyEditorProvider<Lg2Document> {
  private static readonly viewType = 'emu.lg2Viewer';
  private catalog: Catalog | null = null;

  public static register(context: vscode.ExtensionContext): vscode.Disposable {
    const provider = new Lg2EditorProvider(context);
    return vscode.window.registerCustomEditorProvider(Lg2EditorProvider.viewType, provider, {
      supportsMultipleEditorsPerDocument: false,
      webviewOptions: { retainContextWhenHidden: true },
    });
  }

  constructor(private readonly context: vscode.ExtensionContext) {}

  async openCustomDocument(uri: vscode.Uri): Promise<Lg2Document> {
    const data = await vscode.workspace.fs.readFile(uri);
    return new Lg2Document(uri, data);
  }

  async resolveCustomEditor(
    document: Lg2Document,
    webviewPanel: vscode.WebviewPanel
  ): Promise<void> {
    const webview = webviewPanel.webview;
    webview.options = {
      enableScripts: true,
      localResourceRoots: [vscode.Uri.joinPath(this.context.extensionUri, 'media')],
    };

    let payload: object;
    try {
      const catalog = await this.loadCatalog();
      const parsed = parseLg2(document.data);
      const channels = this.buildChannelPayload(
        catalog,
        parsed.raw,
        parsed.sampleCount,
        parsed.header.codeTable
      );
      payload = {
        ok: true,
        fileName: document.uri.path.split('/').pop(),
        header: {
          ...parsed.header,
          sampleRateHz: sampleRateHz(parsed.header),
          durationSeconds: durationSeconds(parsed.header),
          headerSize: LG2_HEADER_SIZE,
          recordSize: LG2_RECORD_SIZE,
          channelCount: LG2_CHANNEL_COUNT,
          loggedChannelCount: channels.length,
          invalidValue: LG2_INVALID_VALUE,
        },
        channels,
      };
    } catch (err) {
      payload = { ok: false, error: err instanceof Error ? err.message : String(err) };
    }

    webview.html = this.getHtml(webview);
    webview.onDidReceiveMessage((msg) => {
      if (msg?.type === 'ready') {
        webview.postMessage({ type: 'data', payload });
      } else if (msg?.type === 'saveCsv') {
        this.saveCsv(document.uri, msg.filename, msg.content);
      }
    });
  }

  private async loadCatalog(): Promise<Catalog> {
    if (this.catalog) {
      return this.catalog;
    }
    const uri = vscode.Uri.joinPath(this.context.extensionUri, 'media', 'catalog.json');
    const bytes = await vscode.workspace.fs.readFile(uri);
    this.catalog = JSON.parse(Buffer.from(bytes).toString('utf-8')) as Catalog;
    return this.catalog;
  }

  // Construit la liste des canaux RÉELLEMENT loggés dans ce fichier.
  // L'ordre n'est pas fixe : le slot record_index contient le canal
  // channel_id = 1100 + code_table[record_index] (uniquement si code > 0).
  // Les métadonnées (label/scale/offset/unité) sont tirées du catalogue PAR channel_id.
  private buildChannelPayload(
    catalog: Catalog,
    raw: Int16Array,
    sampleCount: number,
    codeTable: number[]
  ) {
    const channels = [];
    for (let recordIndex = 0; recordIndex < codeTable.length; recordIndex++) {
      const code = codeTable[recordIndex];
      if (code <= 0) {
        continue; // slot non loggé dans ce fichier
      }
      const channelId = 1100 + code;
      const meta = catalog[String(channelId)];
      const scaleFactor = meta ? meta.scale_factor : 1;
      const offset = meta ? meta.offset : 0;
      const label = meta ? meta.label : `Channel ${channelId}`;
      const unit = meta
        ? meta.display_unit === 'raw'
          ? meta.label_unit ?? 'raw'
          : meta.display_unit
        : 'raw';

      const series: (number | null)[] = new Array(sampleCount);
      let min = Infinity;
      let max = -Infinity;
      let sum = 0;
      let validCount = 0;
      const uniq = new Set<number>();
      for (let s = 0; s < sampleCount; s++) {
        const rawVal = raw[s * LG2_CHANNEL_COUNT + recordIndex];
        if (rawVal === LG2_INVALID_VALUE) {
          series[s] = null;
          continue;
        }
        const v = rawVal * scaleFactor + offset;
        series[s] = v;
        if (v < min) min = v;
        if (v > max) max = v;
        sum += v;
        validCount++;
        uniq.add(rawVal);
      }
      channels.push({
        recordIndex,
        channelId,
        code,
        label,
        unit,
        displayUnit: meta ? meta.display_unit : 'raw',
        scaleStatus: meta ? meta.scale_status : 'unknown',
        scaleFactor,
        series,
        min: validCount ? min : null,
        max: validCount ? max : null,
        mean: validCount ? sum / validCount : null,
        validCount,
        uniqueCount: uniq.size,
        graphable: uniq.size > 1,
      });
    }
    return channels;
  }

  private async saveCsv(sourceUri: vscode.Uri, filename: string, content: string) {
    const dir = vscode.Uri.joinPath(sourceUri, '..');
    const target = await vscode.window.showSaveDialog({
      defaultUri: vscode.Uri.joinPath(dir, filename),
      filters: { CSV: ['csv'] },
    });
    if (!target) {
      return;
    }
    await vscode.workspace.fs.writeFile(target, Buffer.from(content, 'utf-8'));
    vscode.window.showInformationMessage(`Exporté : ${target.path.split('/').pop()}`);
  }

  private getHtml(webview: vscode.Webview): string {
    const nonce = getNonce();
    const scriptUri = webview.asWebviewUri(
      vscode.Uri.joinPath(this.context.extensionUri, 'media', 'main.js')
    );
    const styleUri = webview.asWebviewUri(
      vscode.Uri.joinPath(this.context.extensionUri, 'media', 'style.css')
    );
    return /* html */ `<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="UTF-8" />
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src ${webview.cspSource}; style-src ${webview.cspSource} 'unsafe-inline'; script-src 'nonce-${nonce}';" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <link href="${styleUri}" rel="stylesheet" />
  <title>EMU LG2 Viewer</title>
</head>
<body>
  <div id="app"><p class="loading">Chargement du log…</p></div>
  <script nonce="${nonce}" src="${scriptUri}"></script>
</body>
</html>`;
  }
}

function getNonce(): string {
  let text = '';
  const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
  for (let i = 0; i < 32; i++) {
    text += chars.charAt(Math.floor(Math.random() * chars.length));
  }
  return text;
}
