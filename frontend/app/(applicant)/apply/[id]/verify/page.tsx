import { VerificationFlow } from "@/components/VerificationFlow";

export default function VerifyPage({ params }: { params: { id: string } }) {
  return <VerificationFlow applicationId={params.id} />;
}
