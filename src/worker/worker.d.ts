/** A worker bundled as text (see esbuild.config.mjs). */
declare module "worker:*" {
  const source: string;
  export default source;
}
