/** The `action` of the editor's forms (`entry-editor`, `entry-publish`): the route template, never the real address.
 *  GA4's enhanced measurement sends a form's `action` as `form_destination`; without the attribute that is
 *  `document.URL`, entry id included. Submitting is always handled in JS (`preventDefault`), so this address is
 *  never navigated to. */
export const FORM_ACTION = "/e/:id/edit";
