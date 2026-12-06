import { ApplicationForm } from "@/components/ApplicationForm";

export default function ApplyPage({ params }: { params: { id: string } }) {
  return <ApplicationForm applicationId={params.id} />;
}
