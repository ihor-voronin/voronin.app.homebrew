import { TextField } from "../fields";
import { type CardProps, errorOf, KeySelect } from "./controls";
import { NOTE_PLACE_FALLBACK } from "../../effects/model";
import { optionsOf } from "../../effects/useReferenceKeys";

const PLACES = Object.entries(NOTE_PLACE_FALLBACK).map(([value, label]) => ({ value, label }));

/** `note`: a line of text at a place of the sheet. A conditional effect («у люті», «проти нежиті») is written as a
 * note, never as a number (decision 9). */
export function NoteCard(props: CardProps) {
  const { grant, onPatch, keys } = props;
  return (
    <>
      <KeySelect
        label="Де на листі"
        options={keys ? optionsOf(keys.note_places) : PLACES}
        value={grant.place}
        required
        error={errorOf(props, "place")}
        onChange={(place) => onPatch({ place })}
      />
      <TextField
        label="Текст примітки"
        hint="Наприклад: «+2 до КЗ проти дальніх атак», «у люті: опір холоду»."
        multiline
        required
        maxLength={500}
        value={typeof grant.text === "string" ? grant.text : null}
        error={errorOf(props, "text")}
        onChange={(text) => onPatch({ text: text ?? undefined })}
      />
    </>
  );
}
