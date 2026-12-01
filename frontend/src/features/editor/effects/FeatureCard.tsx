import { TextField } from "../fields";
import { type CardProps, errorOf, UsesFields } from "./controls";

/** `feature`: an ability with no numbers the sheet counts, but maybe with uses per a rest. */
export function FeatureCard(props: CardProps) {
  const { grant, onPatch } = props;
  return (
    <>
      <TextField
        label="Назва вміння"
        required
        maxLength={120}
        value={typeof grant.name === "string" ? grant.name : null}
        error={errorOf(props, "name")}
        onChange={(name) => onPatch({ name: name ?? undefined })}
      />
      <TextField
        label="Що вміння робить"
        multiline
        required
        maxLength={4000}
        value={typeof grant.text === "string" ? grant.text : null}
        error={errorOf(props, "text")}
        onChange={(text) => onPatch({ text: text ?? undefined })}
      />
      <UsesFields {...props} allowCharges={false} />
    </>
  );
}
