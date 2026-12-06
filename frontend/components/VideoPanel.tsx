"use client";

import { Room, RoomEvent, Track } from "livekit-client";
import { useEffect, useRef, useState } from "react";

import { ApiRequestError, api } from "@/lib/api";

type Phase =
  | { name: "idle" }
  | { name: "connecting" }
  | { name: "live" }
  | { name: "unavailable"; message: string }
  | { name: "failed"; message: string };

const PERMISSION_ERRORS = new Set(["NotAllowedError", "PermissionDeniedError", "NotFoundError"]);

/**
 * Optional step: joins this application's LiveKit room and shows the person their own
 * camera. Nothing here is analysed yet; it sets up the media path a later slice uses.
 */
export function VideoPanel({ applicationId }: { applicationId: string }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const roomRef = useRef<Room | null>(null);
  const [phase, setPhase] = useState<Phase>({ name: "idle" });

  useEffect(
    () => () => {
      void roomRef.current?.disconnect();
    },
    [],
  );

  async function connect() {
    setPhase({ name: "connecting" });
    try {
      const session = await api.startVideoSession(applicationId);
      const room = new Room();
      roomRef.current = room;
      room.on(RoomEvent.Disconnected, () => setPhase({ name: "idle" }));
      await room.connect(session.server_url, session.participant_token);
      await room.localParticipant.enableCameraAndMicrophone();
      const camera = room.localParticipant.getTrackPublication(Track.Source.Camera)?.videoTrack;
      if (camera && videoRef.current) camera.attach(videoRef.current);
      setPhase({ name: "live" });
    } catch (caught) {
      void roomRef.current?.disconnect();
      roomRef.current = null;
      if (caught instanceof ApiRequestError && caught.error.code === "video_not_configured") {
        setPhase({ name: "unavailable", message: caught.error.message });
      } else if (caught instanceof ApiRequestError) {
        setPhase({ name: "failed", message: caught.error.message });
      } else if (caught instanceof Error && PERMISSION_ERRORS.has(caught.name)) {
        setPhase({
          name: "failed",
          message:
            "Camera or microphone access was blocked. Allow access in your browser settings, or continue without video.",
        });
      } else {
        setPhase({
          name: "failed",
          message: "Could not start the video session. Try again, or continue without video.",
        });
      }
    }
  }

  async function leave() {
    await roomRef.current?.disconnect();
    roomRef.current = null;
    setPhase({ name: "idle" });
  }

  const live = phase.name === "live";
  return (
    <div>
      <video
        ref={videoRef}
        className={live ? "video-frame" : "video-frame is-hidden"}
        muted
        playsInline
        aria-label="Your camera preview"
      />
      {phase.name === "unavailable" && (
        <div className="alert alert-info" role="status">
          <p>{phase.message}</p>
        </div>
      )}
      {phase.name === "failed" && (
        <div className="alert alert-error" role="alert">
          <p>{phase.message}</p>
        </div>
      )}
      {live ? (
        <button type="button" className="button button-quiet" onClick={leave}>
          Turn off camera and microphone
        </button>
      ) : (
        <button
          type="button"
          className="button button-quiet"
          onClick={connect}
          disabled={phase.name === "connecting"}
        >
          {phase.name === "connecting" ? "Connecting…" : "Turn on camera and microphone"}
        </button>
      )}
    </div>
  );
}
