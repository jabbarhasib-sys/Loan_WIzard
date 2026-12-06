/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type Aadhaar = string;
export type DateOfBirth = string;
export type Pan = string;
export type Region = string;

/**
 * Request body. The full numbers live only inside this object, never in storage.
 */
export interface IdentitySubmission {
  aadhaar: Aadhaar;
  date_of_birth: DateOfBirth;
  pan: Pan;
  region: Region;
}
