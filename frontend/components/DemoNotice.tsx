export function DemoNotice({ text }: { text?: string }) {
  return (
    <p className="notice" role="note">
      {text ?? "Synthetic demo. Use fictional details only. Nothing entered here is verified."}
    </p>
  );
}
