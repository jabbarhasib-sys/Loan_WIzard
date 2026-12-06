/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type ExpiresAt = string;
export type ParticipantIdentity = string;
export type ParticipantToken = string;
export type RoomName = string;
export type ServerUrl = string;

export interface VideoSessionView {
  expires_at: ExpiresAt;
  participant_identity: ParticipantIdentity;
  participant_token: ParticipantToken;
  room_name: RoomName;
  server_url: ServerUrl;
}
