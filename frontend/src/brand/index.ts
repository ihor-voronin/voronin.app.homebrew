// The voronin.app brand UI kit (`vo-*` components, package voronin.app.brand pinned in package.json, docs in its
// docs/components/). The package is a script that fills `window.Voronin`; the app imports the components from here.
import "./react-global";
import "voronin.app.brand/components";

export const { Avatar, Button, Card, Checkbox, Dialog, EmptyState, Field, Notice, Radio, Row, Rows, Section, SiteFooter, SiteHeader, Spinner, Switch, Tabs, Tag } =
  window.Voronin;
