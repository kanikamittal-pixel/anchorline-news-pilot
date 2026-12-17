export const metadata = { title: "Privacy policy - Anchorline News Pilot" };

export default function Privacy() {
  return (
    <main style={{ maxWidth: 720, margin: "40px auto", padding: "0 20px", fontFamily: "system-ui, sans-serif", lineHeight: 1.6 }}>
      <h1>Anchorline News Pilot: privacy policy</h1>
      <p>Anchorline News Pilot is a student paper-trading project. It uses a single Gmail mailbox that its owner controls.</p>
      <ul>
        <li><b>What it reads:</b> only messages in that mailbox that look like pilot instructions (from the approved sender or about the pilot). Other mail is not read.</li>
        <li><b>What it sends:</b> a daily trading report and confirmations to the approved sender.</li>
        <li><b>What it stores:</b> sender, subject, a short excerpt and the decision taken, for the pilot dashboard. Nothing is sold or shared with third parties.</li>
        <li><b>Money:</b> no real money. Trading is on an Alpaca paper account only.</li>
        <li><b>Deletion:</b> contact the project owner and the stored emails will be deleted.</li>
      </ul>
    </main>
  );
}
