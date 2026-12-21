import * as vscode from 'vscode';
import { parseEm2 } from './em2parser';

export function activate(context: vscode.ExtensionContext): void {
  context.subscriptions.push(Em2EditorProvider.register(context));
}

export function deactivate(): void {}

class Em2Document implements vscode.CustomDocument {
  constructor(
    public readonly uri: vscode.Uri,
    public readonly data: Uint8Array
  ) {}
  dispose(): void {}
}

class Em2EditorProvider implements vscode.CustomReadonlyEditorProvider<Em2Document> {
  private static readonly viewType = 'emu.em2Viewer';

  public static register(context: vscode.ExtensionContext): vscode.Disposable {
    return vscode.window.registerCustomEditorProvider(
      Em2EditorProvider.viewType,
      new Em2EditorProvider(context),
      {
        supportsMultipleEditorsPerDocument: false,
        webviewOptions: { retainContextWhenHidden: true },
      }
    );
  }

  constructor(private readonly context: vscode.ExtensionContext) {}

  async openCustomDocument(uri: vscode.Uri): Promise<Em2Document> {
    const data = await vscode.workspace.fs.readFile(uri);
    return new Em2Document(uri, data);
  }

  async resolveCustomEditor(document: Em2Document, panel: vscode.WebviewPanel): Promise<void> {
    const webview = panel.webview;
    webview.options = {
      enableScripts: true,
      localResourceRoots: [vscode.Uri.joinPath(this.context.extensionUri, 'media')],
    };

    let payload: object;
    try {
      const em2 = parseEm2(document.data);
      payload = {
        ok: true,
        fileName: document.uri.path.split('/').pop(),
        fileSize: em2.fileSize,
        maps: em2.maps,
        params: em2.params,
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

  private async saveCsv(sourceUri: vscode.Uri, filename: string, content: string): Promise<void> {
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
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src ${webview.cspSource} 'unsafe-inline'; script-src 'nonce-${nonce}';" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <link href="${styleUri}" rel="stylesheet" />
  <title>EMU EM2 Viewer</title>
</head>
<body>
  <div id="app"><p class="loading">Chargement de la cartographie…</p></div>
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
