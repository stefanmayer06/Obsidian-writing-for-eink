import type InkNotebookPlugin from "../main";
import { Notice } from "obsidian";
import { normalizeEndpoint } from "../core/azureParse";
import { PACK_BYTES, PACK_LANGUAGES } from "../core/handwriting/pack";
import { testImagePng } from "./azureClient";
import { positiveInt, renderSettingItems, settingStore, trimmed, type InkSetting } from "./settingItems";

export const AZURE_PORTAL_URL = "https://portal.azure.com/#create/Microsoft.CognitiveServicesComputerVision";
export const README_URL = "https://github.com/stefanmayer06/Obsidian-writing-for-eink#readme";

interface RecognitionOptions {
  /** Show every setting of the engine. */
  advanced?: boolean;
  /** Draw the settings again: another engine has other settings. */
  refresh: () => void;
}

/**
 * Handwriting recognition settings (on this device, or Azure AI Vision with
 * the user's own key), shared by the settings tab and the setup assistant.
 */
export function recognitionItems(plugin: InkNotebookPlugin, opts: RecognitionOptions): InkSetting[] {
  const engine: InkSetting = {
    name: "Read handwriting with",
    desc: "On this device: private, free and offline, after one download; it reads English best. Azure AI Vision: sends pictures of your handwriting to Microsoft, with your own key.",
    aliases: ["OCR", "handwriting", "offline", "local", "Azure"],
    control: {
      type: "dropdown",
      key: "recognition",
      options: { local: "This device (offline)", azure: "Azure AI Vision (online)" },
      after: () => {
        plugin.recognitionChanged();
        opts.refresh();
      },
    },
  };
  return [engine, ...(plugin.settings.recognition === "local" ? localItems(plugin, opts) : azureItems(plugin, opts))];
}

function localItems(plugin: InkNotebookPlugin, opts: RecognitionOptions): InkSetting[] {
  const local = plugin.localOcr;
  const mb = Math.round(PACK_BYTES / 1e6);
  const { lines, ms } = local.stats;
  const speed = lines > 0 ? ` ${lines} line(s) read since Obsidian started, ${Math.round(ms / lines)} ms each.` : "";
  return [
    {
      name: "Handwriting model",
      desc: local.installed
        ? `✓ On this device. Your handwriting is read here and never leaves it.${speed}`
        : `Needs one download of ${mb} MB. After that no connection is used: your handwriting is read on this device and never leaves it.`,
      aliases: ["download", "offline"],
      render: (setting) => {
        if (local.installed) {
          setting.addButton((b) =>
            b.setButtonText("Remove").onClick(async () => {
              await local.remove();
              opts.refresh();
            }),
          );
          return;
        }
        setting.addButton((b) => {
          const busy = () => b.setButtonText("Downloading…").setDisabled(true);
          b.setButtonText(`Download (${mb} MB)`)
            .setCta()
            .onClick(async () => {
              busy();
              try {
                await local.download();
                new Notice("Handwriting is now read on this device.");
                plugin.recognitionChanged();
              } catch (e) {
                new Notice(`Ink Notebook: ${e instanceof Error ? e.message : String(e)}`, 10000);
              }
              opts.refresh();
            });
          if (local.isDownloading) busy();
        });
      },
    },
    {
      name: "Language of your notes",
      desc: "Its words help with letters that are hard to read; automatic means Obsidian's language and English. Other languages with Latin letters are read too, without that help.",
      control: {
        type: "dropdown",
        key: "localLanguage",
        options: { auto: "Automatic", ...PACK_LANGUAGES },
        after: () => plugin.recognitionChanged(),
      },
    },
  ];
}

function azureItems(plugin: InkNotebookPlugin, opts: RecognitionOptions): InkSetting[] {
  const s = plugin.settings;
  const items: InkSetting[] = [
    {
      name: "Azure AI Vision",
      desc: "Handwriting recognition with your own key. The free tier (F0) covers 5,000 images per month.",
      aliases: ["OCR", "handwriting", "Azure"],
      render: (setting) => {
        setting.descEl.appendText(" ");
        setting.descEl.createEl("a", { text: "Create a resource", href: AZURE_PORTAL_URL });
        setting.descEl.appendText(" · ");
        setting.descEl.createEl("a", { text: "Step-by-step guide", href: README_URL });
      },
    },
    {
      name: "Azure endpoint",
      desc: "From your Azure AI Vision (Computer Vision) resource → Keys and Endpoint. Example: https://my-notes.cognitiveservices.azure.com",
      render: (setting) => {
        setting.addText((t) => {
          t.setPlaceholder("https://<name>.cognitiveservices.azure.com")
            .setValue(s.azureEndpoint)
            .onChange(async (v) => {
              s.azureEndpoint = v.trim();
              s.azureDetectedApi = "";
              await plugin.saveSettings();
            });
          t.inputEl.addClass("ink-wide-input");
          t.inputEl.addEventListener("blur", () => {
            const n = normalizeEndpoint(t.getValue());
            if (n && n !== t.getValue()) {
              t.setValue(n);
              s.azureEndpoint = n;
              void plugin.saveSettings();
            }
          });
        });
      },
    },
    {
      name: "Azure key",
      desc: `KEY 1 or KEY 2 of the same resource. It is stored in this vault's plugin settings (${plugin.manifest.dir ?? `${plugin.app.vault.configDir}/plugins/${plugin.manifest.id}`}/data.json).`,
      render: (setting) => {
        setting.addText((t) => {
          t.setPlaceholder("Paste your key")
            .setValue(s.azureKey)
            .onChange(async (v) => {
              s.azureKey = v.trim();
              await plugin.saveSettings();
            });
          t.inputEl.type = "password";
          t.inputEl.addClass("ink-wide-input");
        });
      },
    },
    {
      name: "Test connection",
      desc: "Sends a tiny test image to Azure.",
      render: (setting) => {
        const status = setting.descEl.createDiv({ cls: "ink-test-status" });
        setting.addButton((b) =>
          b.setButtonText("Test").onClick(async () => {
            status.setText("Testing…");
            status.className = "ink-test-status";
            b.setDisabled(true);
            try {
              const png = await testImagePng();
              const r = await plugin.ocr.testConnection(png);
              status.setText(`✓ Connected (API ${r.api}). Azure read: "${r.text || "(nothing)"}"`);
              status.addClass("is-ok");
              void plugin.processQueue();
            } catch (e) {
              status.setText(`✗ ${e instanceof Error ? e.message : String(e)}`);
              status.addClass("is-error");
            } finally {
              b.setDisabled(false);
            }
          }),
        );
      },
    },
  ];
  if (!opts.advanced) return items;
  items.push(
    {
      name: "API version",
      desc: "Automatic tries Image Analysis 4.0 first and falls back to Read 3.2 (available in more regions).",
      control: {
        type: "dropdown",
        key: "azureApi",
        options: { auto: "Automatic", v4: "Image Analysis 4.0", "v3.2": "Read 3.2" },
        after: async () => {
          s.azureDetectedApi = "";
          await plugin.saveSettings();
        },
      },
    },
    {
      name: "Language hint",
      desc: 'Optional two-letter code such as "de" or "en" (Read 3.2 only). Leave empty for automatic detection.',
      control: { type: "text", key: "azureLanguage", placeholder: "auto", parse: trimmed },
    },
    {
      name: "Requests per minute",
      desc: "The free tier allows 20 per minute.",
      control: { type: "number", key: "requestsPerMinute", min: 1, parse: positiveInt },
    },
  );
  return items;
}

/** The recognition settings for the setup assistant. */
export function renderRecognitionSettings(container: HTMLElement, plugin: InkNotebookPlugin): void {
  const draw = () => {
    container.empty();
    renderSettingItems(container, recognitionItems(plugin, { refresh: draw }), settingStore(plugin));
  };
  draw();
}
