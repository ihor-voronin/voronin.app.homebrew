import { Field } from "../../../brand";
import { BoolField, BoundedIntField, TextField } from "../fields";
import { abilityOptions, type CardProps, DiceField, errorOf, KeySelect, UsesFields } from "./controls";
import { ABILITY_KEYS, ACTIVATION_OPTIONS, isObject } from "../../effects/model";
import { optionsOf } from "../../effects/useReferenceKeys";

const ROLLS = [
  { value: "none", label: "без кидка" },
  { value: "attack", label: "кидок атаки" },
  { value: "save", label: "рятівний кидок цілі" },
];
const FIXED = "number";

/** `action`: a thing the character does from the «Дії» tab: its name and text, how it is activated, how often (uses
 * per a rest or a cost in charges), an attack or a saving throw, and its damage. */
export function ActionCard(props: CardProps) {
  const { grant, onPatch, keys } = props;
  const abilities = abilityOptions(keys);
  const roll = isObject(grant.attack) ? "attack" : isObject(grant.save) ? "save" : "none";
  const attack = isObject(grant.attack) ? grant.attack : {};
  const save = isObject(grant.save) ? grant.save : {};
  const damage = isObject(grant.damage) ? grant.damage : null;
  const dcOptions = [
    { value: "own", label: "КС заклять персонажа" },
    ...abilities.map(({ value, label }) => ({ value: `8+prof+${value}`, label: `8 + бонус майстерності + ${label}` })),
    { value: FIXED, label: "стале число" },
  ];
  const dc = save.dc;
  return (
    <>
      <TextField
        label="Назва дії"
        required
        maxLength={120}
        value={typeof grant.name === "string" ? grant.name : null}
        error={errorOf(props, "name")}
        onChange={(name) => onPatch({ name: name ?? undefined })}
      />
      <TextField
        label="Що дія робить"
        multiline
        required
        maxLength={4000}
        value={typeof grant.text === "string" ? grant.text : null}
        error={errorOf(props, "text")}
        onChange={(text) => onPatch({ text: text ?? undefined })}
      />
      <div className="app-feature-uses">
        <KeySelect
          label="Активація"
          options={ACTIVATION_OPTIONS}
          value={grant.activation}
          required
          error={errorOf(props, "activation")}
          onChange={(activation) => onPatch({ activation })}
        />
        <TextField
          label="Дальність"
          note="необов'язково"
          maxLength={60}
          hint="У футах, як у книзі: 30 фт, на дотик, конус 15 фт."
          value={typeof grant.range === "string" ? grant.range : null}
          error={errorOf(props, "range")}
          onChange={(range) => onPatch({ range: range ?? undefined })}
        />
      </div>
      <UsesFields {...props} allowCharges />
      <Field
        as="select"
        label="Кидок"
        options={ROLLS}
        value={roll}
        onChange={(event) => {
          const next = event.target.value;
          if (next === "attack") onPatch({ attack: { ability: "str" }, save: undefined });
          else if (next === "save") onPatch({ attack: undefined, save: { ability: "dex", dc: "own" } });
          else onPatch({ attack: undefined, save: undefined });
        }}
      />
      {roll === "attack" ? (
        <div className="app-feature-uses">
          <Field
            as="select"
            label="Атака за"
            options={[...abilities.map(({ value, label }) => ({ value, label: `${label} + бонус майстерності` })), { value: FIXED, label: "стале число" }]}
            value={typeof attack.bonus === "number" ? FIXED : typeof attack.ability === "string" ? attack.ability : "str"}
            error={typeof attack.bonus === "number" ? undefined : errorOf(props, "attack")}
            onChange={(event) => onPatch({ attack: event.target.value === FIXED ? { bonus: 5 } : { ability: event.target.value } })}
          />
          {typeof attack.bonus === "number" ? (
            <BoundedIntField
              label="Бонус атаки"
              min={-5}
              max={20}
              nullable={false}
              value={attack.bonus}
              error={errorOf(props, "attack")}
              onChange={(bonus) => bonus !== null && onPatch({ attack: { bonus } })}
            />
          ) : null}
        </div>
      ) : null}
      {roll === "save" ? (
        <div className="app-feature-uses">
          <KeySelect
            label="Рятівний кидок"
            options={abilities}
            value={save.ability}
            required
            error={errorOf(props, "save.ability")}
            onChange={(ability) => onPatch({ save: { ...save, ability } })}
          />
          <Field
            as="select"
            label="КС"
            options={dcOptions}
            value={typeof dc === "number" ? FIXED : typeof dc === "string" ? dc : "own"}
            error={typeof dc === "number" ? undefined : errorOf(props, "save.dc")}
            onChange={(event) => onPatch({ save: { ...save, dc: event.target.value === FIXED ? 13 : event.target.value } })}
          />
          {typeof dc === "number" ? (
            <BoundedIntField
              label="КС: число"
              bound="КС"
              min={1}
              max={30}
              nullable={false}
              value={dc}
              error={errorOf(props, "save.dc")}
              onChange={(next) => next !== null && onPatch({ save: { ...save, dc: next } })}
            />
          ) : null}
        </div>
      ) : null}
      <BoolField
        label="Завдає шкоди"
        value={damage !== null}
        onChange={(on) => onPatch({ damage: on ? { dice: "1d6" } : undefined })}
      />
      {damage ? (
        <div className="app-feature-uses">
          <DiceField label="Кості шкоди" required nullable={false} value={damage.dice} error={errorOf(props, "damage.dice")} onChange={(dice) => onPatch({ damage: { ...damage, dice } })} />
          <KeySelect
            label="Вид шкоди"
            options={optionsOf(keys?.damage_types)}
            value={damage.type}
            required
            error={errorOf(props, "damage.type")}
            onChange={(type) => onPatch({ damage: { ...damage, type } })}
          />
          <KeySelect
            label="Додати модифікатор"
            options={abilities.filter((option) => (ABILITY_KEYS as readonly string[]).includes(option.value))}
            value={damage.add}
            error={errorOf(props, "damage.add")}
            onChange={(add) => onPatch({ damage: { ...damage, add } })}
          />
        </div>
      ) : null}
    </>
  );
}
