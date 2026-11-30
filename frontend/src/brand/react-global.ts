// The brand's components are a script that takes React from `window.React` while it loads, so this module must be
// evaluated before it (see ./index.ts: imports run in the order they are written).
import React from "react";

(window as unknown as { React: typeof React }).React = React;
