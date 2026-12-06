import Link from "next/link";

import { ApiRequestError } from "@/lib/api";

/** Page-level failure: says what happened and offers the way out. */
export function ErrorSummary({ error }: { error: ApiRequestError }) {
  return (
    <div className="alert alert-error" role="alert">
      <p>{error.error.message}</p>
      {error.error.code === "application_not_found" && (
        <p>
          <Link href="/">Start a new application</Link>
        </p>
      )}
    </div>
  );
}
