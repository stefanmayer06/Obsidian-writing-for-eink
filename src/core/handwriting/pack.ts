/** The files on-device handwriting recognition needs, in one download (made by models/build-pack.py). */

export const PACK_VERSION = 1;
export const PACK_FILE = `handwriting-${PACK_VERSION}.pack`;
export const PACK_SHA256 = "d6c440c7c376add4bc9dad623337be15980a7ce710b901a1cd060963aa2badab";
export const PACK_BYTES = 11355998;

const REPO = "https://raw.githubusercontent.com/stefanmayer06/Obsidian-writing-for-eink";
/** Where it is downloaded from (the commit that added it, or else the branches); whatever comes back is used only if it has the SHA-256 above. */
export const PACK_URLS: readonly string[] = ["da9b7cc5372655cccde2ad420984afd33febe442", "main", "develop"].map((ref) => `${REPO}/${ref}/models/${PACK_FILE}`);

/** Languages with a word list in the pack. */
export const PACK_LANGUAGES = {
  en: "English",
  de: "German",
  fr: "French",
  es: "Spanish",
  it: "Italian",
  nl: "Dutch",
  pt: "Portuguese",
} as const;
export type PackLanguage = keyof typeof PACK_LANGUAGES;

/** The word lists to use: the one chosen, or (auto) Obsidian's language and English. */
export function lexiconLanguages(choice: string, appLanguage: string): PackLanguage[] {
  const known = (l: string): l is PackLanguage => Object.prototype.hasOwnProperty.call(PACK_LANGUAGES, l);
  if (known(choice)) return [choice];
  const app = appLanguage.toLowerCase().split(/[-_]/)[0];
  return known(app) && app !== "en" ? [app, "en"] : ["en"];
}

export interface Pack {
  chars: string[];
  file(name: string): Uint8Array;
}

/** Read an unpacked (gunzipped) pack. */
export function readPack(raw: ArrayBuffer): Pack {
  const bytes = new Uint8Array(raw);
  if (new TextDecoder().decode(bytes.subarray(0, 8)) !== "INKPACK1") throw new Error("This is not a handwriting model");
  const length = new DataView(raw).getUint32(8, true);
  const header = JSON.parse(new TextDecoder().decode(bytes.subarray(12, 12 + length))) as { chars: string[]; files: Record<string, [number, number]> };
  const base = 12 + length;
  return {
    chars: header.chars,
    file: (name) => {
      const at = header.files[name];
      if (!at) throw new Error(`The handwriting model has no ${name}`);
      return bytes.slice(base + at[0], base + at[0] + at[1]);
    },
  };
}
