import { type ReactElement, cloneElement } from "react";

export function Field(props: {
  id: string;
  label: string;
  hint?: string;
  error?: string;
  children: ReactElement;
}) {
  const { id, label, hint, error, children } = props;
  return (
    <div className={error ? "field field-invalid" : "field"}>
      <label htmlFor={id}>{label}</label>
      {hint && <p className="hint">{hint}</p>}
      {cloneElement(children, {
        "aria-invalid": error ? true : undefined,
        "aria-describedby": error ? `${id}-error` : undefined,
      })}
      {error && (
        <p className="field-error" id={`${id}-error`}>
          {error}
        </p>
      )}
    </div>
  );
}
