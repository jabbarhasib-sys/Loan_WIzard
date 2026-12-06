import { CaseDetailView } from "@/components/admin/CaseDetailView";

export default function CasePage({ params }: { params: { id: string } }) {
  return <CaseDetailView caseId={params.id} />;
}
