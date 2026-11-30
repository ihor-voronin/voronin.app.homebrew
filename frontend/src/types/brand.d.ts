// The brand's React components are a script that fills `window.Voronin` (see src/brand/index.ts); its own
// declaration file types that global.
// The package ships its declarations but exports only the script, so they are pulled in by path.
// eslint-disable-next-line @typescript-eslint/triple-slash-reference
/// <reference path="../../node_modules/voronin.app.brand/components/index.d.ts" />
declare module "voronin.app.brand/components";
