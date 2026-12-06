import { ReviewPanel } from "@/components/ReviewPanel";

export default function ReviewPage({ params }: { params: { id: string } }) {
  return <ReviewPanel applicationId={params.id} />;
}
