import { InteractiveLoanPrism } from "@/components/3d/InteractiveLoanPrism";
import { Tilt3DCard } from "@/components/3d/Tilt3DCard";
import { LoanWizardHero } from "@/components/LoanWizardHero";
import { StartButton } from "@/components/StartButton";

const STACK_LAYERS = [
  {
    num: "01",
    title: "Verified Facts",
    detail: "Claims stay separate from provider-checked bureau, income, and identity data.",
  },
  {
    num: "02",
    title: "Consent & V-CIP",
    detail: "Multilingual scripted consent, LiveKit room access, and expiring liveness steps.",
  },
  {
    num: "03",
    title: "Two-Pass Rules",
    detail: "Fail-closed YAML eligibility and affordability policies with full replay hashes.",
  },
  {
    num: "04",
    title: "Risk & Pricing",
    detail: "Deterministic risk banding and EMI resize loops capped to policy limits.",
  },
  {
    num: "05",
    title: "Human Review",
    detail: "Side-by-side comparison ledger with non-overridable guardrails and audit logs.",
  },
];

export default function Home() {
  return (
    <>
      <LoanWizardHero />

      <main className="home-below">
        <section id="simulator" className="home-section">
          <div className="section-head">
            <span className="section-eyebrow">Interactive 3D Offer Lab</span>
            <h2 className="section-heading">
              Test principal, tenure, and <em>risk-band pricing</em>
            </h2>
            <p className="section-sub">
              Drag the 3D credit vault and tune your parameters before launching a demo application.
            </p>
          </div>
          <InteractiveLoanPrism />
        </section>

        <section id="workflow" className="home-section">
          <div id="policy" className="section-head">
            <span className="section-eyebrow">Architecture</span>
            <h2 className="section-heading">
              Five deterministic layers, <em>zero LLM guesswork</em>
            </h2>
            <p className="section-sub">
              Every eligibility decision and EMI calculation runs through versioned rules and
              immutable replay hashes.
            </p>
          </div>

          <div className="stack-grid">
            {STACK_LAYERS.map((layer) => (
              <Tilt3DCard key={layer.num} className="navy-card stack-card" intensity={8}>
                <div>
                  <span className="stack-num">{layer.num}</span>
                  <h3>{layer.title}</h3>
                </div>
                <p>{layer.detail}</p>
              </Tilt3DCard>
            ))}
          </div>

          <div className="home-cta-bar navy-card">
            <div>
              <strong>Ready to run the full V-CIP + Policy flow?</strong>
              <span>
                Synthetic PANs like <code>TSTPC1234X</code> let you test clean passes, mismatches,
                and fraud blocks.
              </span>
            </div>
            <StartButton />
          </div>
        </section>
      </main>
    </>
  );
}
