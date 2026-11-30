import { Component, type ReactNode } from "react";

import { Button, Notice } from "../brand";
import { reportError } from "../errors";

interface Props {
  children: ReactNode;
  /** What «Перезавантажити» does; the page reload unless a test says otherwise. */
  onReload?: () => void;
}

/** A render error shows this instead of a blank page. The editor keeps its draft in `localStorage` until the server
 * saved it, so a reload loses nothing. The error goes to GlitchTip (when it is on) without the component stack. */
export class ErrorBoundary extends Component<Props, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  componentDidCatch(error: Error): void {
    reportError(error);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    const reload = this.props.onReload ?? (() => window.location.reload());
    return (
      <div className="vo-page app-notice">
        <Notice tone="error" title="Щось пішло не так. Ваші зміни збережено локально.">
          <Button variant="primary" type="button" onClick={reload}>
            Перезавантажити
          </Button>
        </Notice>
      </div>
    );
  }
}
