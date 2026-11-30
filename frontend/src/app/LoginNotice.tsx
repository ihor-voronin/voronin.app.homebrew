import { useEffect, useState } from "react";
import { useLocation, useSearchParams } from "react-router-dom";

import { Notice } from "../brand";

/** The server sends a failed sign-in back with `?login_error=<code>`. */
const MESSAGES: Record<string, string> = {
  expired: "Вхід тривав задовго — спробуйте ще раз.",
  failed: "Не вдалося увійти. Спробуйте ще раз.",
  cancelled: "Вхід скасовано.",
  unavailable: "id.voronin.app зараз недоступний. Спробуйте за хвилину.",
};

/** The reason, in a Notice on the page the sign-in came back to. The code leaves the address at once (a reload or a
 * shared link must not repeat it) and the message stays until the person moves to another page. */
export function LoginNotice() {
  const { pathname } = useLocation();
  const [params, setParams] = useSearchParams();
  const [shown, setShown] = useState<{ code: string; pathname: string } | null>(null);
  const code = params.get("login_error");

  useEffect(() => {
    if (code === null) return;
    if (code in MESSAGES) setShown({ code, pathname });
    const rest = new URLSearchParams(params);
    rest.delete("login_error");
    setParams(rest, { replace: true });
  }, [code, params, pathname, setParams]);

  if (!shown || shown.pathname !== pathname) return null;
  return (
    <div className="vo-page app-notice">
      <Notice tone="error" title={MESSAGES[shown.code]} />
    </div>
  );
}
