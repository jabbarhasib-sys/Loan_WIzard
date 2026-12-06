import { DemoNotice } from "@/components/DemoNotice";
import { StartButton } from "@/components/StartButton";

export default function Home() {
  return (
    <>
      <DemoNotice />
      <h1>Apply for a loan in a few minutes</h1>
      <p className="lede">
        Answer six questions, check what you entered, then submit. This demo never makes a lending
        decision: a submitted application only waits for review.
      </p>
      <StartButton />
    </>
  );
}
