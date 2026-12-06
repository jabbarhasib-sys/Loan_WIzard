/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type Code = string;
export type Code1 = string;
export type Field = string | null;
export type Message = string;
export type FieldErrors = FieldError[];
export type Message1 = string;

export interface ApiError {
  code: Code;
  field_errors: FieldErrors;
  message: Message1;
}
export interface FieldError {
  code: Code1;
  field: Field;
  message: Message;
}
